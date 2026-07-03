import os
import uuid
import pdfplumber
from pypdf import PdfReader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from app.db.vector import save_chunks_to_supabase_with_pages, supabase
from app.core.config import CHUNK_SIZE, CHUNK_OVERLAP


def load_pages_from_pdf(file_path: str) -> list[dict]:
    """Ekstrak teks per halaman menggunakan pdfplumber — lebih akurat"""
    pages = []
    with pdfplumber.open(file_path) as pdf:
        for i, page in enumerate(pdf.pages):
            text = page.extract_text()
            if text and text.strip():
                pages.append({
                    "page_number": i + 1,
                    "text": text.strip(),
                })
    return pages


def find_page_for_chunk(chunk: str, pages: list[dict]) -> int:
    """
    Cari halaman yang mengandung teks chunk menggunakan substring matching.
    Ambil 80 karakter unik dari tengah chunk sebagai penanda.
    """
    # Ambil substring dari tengah chunk — lebih unik dari awal/akhir
    mid = len(chunk) // 2
    sample = chunk[max(0, mid - 40): mid + 40].strip()

    # Cari halaman yang mengandung sample tersebut
    for page in pages:
        if sample in page["text"]:
            return page["page_number"]

    # Fallback: coba 60 karakter pertama
    sample_start = chunk[:60].strip()
    for page in pages:
        if sample_start in page["text"]:
            return page["page_number"]

    # Fallback terakhir: cari halaman dengan overlap terbanyak per kalimat
    sentences = [s.strip() for s in chunk.split('.') if len(s.strip()) > 20]
    best_page = pages[0]["page_number"] if pages else 1
    best_score = 0

    for page in pages:
        score = sum(1 for s in sentences if s in page["text"])
        if score > best_score:
            best_score = score
            best_page = page["page_number"]

    return best_page


def process_document(file_path: str, filename: str) -> dict:
    """
    Proses PDF: ekstrak teks per halaman → chunking → deteksi halaman akurat → embedding → simpan
    """
    # 1. Ekstrak teks per halaman
    pages = load_pages_from_pdf(file_path)
    if not pages:
        return {"status": "error", "message": "PDF tidak dapat dibaca (kemungkinan PDF berbasis gambar/scan)"}

    # 2. Gabungkan semua teks untuk chunking
    full_text = "\n\n".join([p["text"] for p in pages])

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n\n", "\n", ".", " "]
    )
    chunks = splitter.split_text(full_text)

    if not chunks:
        return {"status": "error", "message": "Tidak ada teks yang bisa diekstrak"}

    # 3. Tentukan halaman untuk setiap chunk dengan substring matching
    chunks_with_pages = []
    for chunk in chunks:
        page_number = find_page_for_chunk(chunk, pages)
        chunks_with_pages.append({
            "content": chunk,
            "page_number": page_number,
        })

    # 4. Simpan metadata dokumen ke Supabase
    document_id = str(uuid.uuid4())
    total_pages = len(PdfReader(file_path).pages)
    preview_text = pages[0]["text"][:500] if pages else ""

    supabase.table("documents").insert({
        "id": document_id,
        "filename": filename,
        "file_path": file_path,
        "total_pages": total_pages,
        "total_chunks": len(chunks_with_pages),
        "status": "aktif",
        "preview_text": preview_text,
    }).execute()

    # 5. Simpan chunks + embedding + page_number ke Supabase
    save_chunks_to_supabase_with_pages(chunks_with_pages, document_id, filename)

    return {
        "status": "success",
        "document_id": document_id,
        "filename": filename,
        "total_pages": total_pages,
        "total_chunks": len(chunks_with_pages),
        "preview_text": preview_text[:300],
    }


def delete_document(document_id: str):
    """Hapus dokumen dan semua chunks-nya"""
    supabase.table("document_chunks").delete().eq("document_id", document_id).execute()
    supabase.table("documents").delete().eq("id", document_id).execute()


def get_all_documents() -> list:
    """Ambil semua dokumen dari Supabase"""
    result = supabase.table("documents").select("*").order("created_at", desc=True).execute()
    return result.data or []