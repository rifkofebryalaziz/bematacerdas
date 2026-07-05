import os
import uuid
import pdfplumber
from pypdf import PdfReader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from app.db.vector import save_chunks_to_supabase_with_pages, supabase
from app.core.config import CHUNK_SIZE, CHUNK_OVERLAP


def extract_page_text(page) -> str:
    """
    Ekstrak teks dengan deteksi kolom otomatis.
    Mencegah teks antar kolom tercampur pada layout multi-kolom (brosur, jurnal).
    """
    words = page.extract_words()
    if not words:
        return page.extract_text() or ""

    page_width = page.width

    # Deteksi celah horizontal signifikan antar kata → kemungkinan batas kolom
    xs = sorted(w['x0'] for w in words)
    gaps = [(a + b) / 2 for a, b in zip(xs, xs[1:]) if (b - a) > page_width * 0.04]

    boundaries = [0] + sorted(set(round(g) for g in gaps)) + [page_width]

    # Kelompokkan kata ke kolom berdasarkan posisi x0
    columns = [[] for _ in range(len(boundaries) - 1)]
    for w in words:
        for idx in range(len(boundaries) - 1):
            if boundaries[idx] <= w['x0'] < boundaries[idx + 1]:
                columns[idx].append(w)
                break

    # Susun ulang tiap kolom: urut atas→bawah, dalam baris urut kiri→kanan
    column_texts = []
    for col in columns:
        if not col:
            continue
        lines = {}
        for w in col:
            key = round(w['top'] / 3)  # toleransi baris ~3px
            lines.setdefault(key, []).append(w)
        text_lines = [
            ' '.join(w['text'] for w in sorted(lines[k], key=lambda w: w['x0']))
            for k in sorted(lines.keys())
        ]
        column_texts.append('\n'.join(text_lines))

    return '\n\n'.join(column_texts)


def load_pages_from_pdf(file_path: str) -> list[dict]:
    """Ekstrak teks per halaman dengan penanganan kolom"""
    pages = []
    with pdfplumber.open(file_path) as pdf:
        for i, page in enumerate(pdf.pages):
            text = extract_page_text(page)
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
    mid = len(chunk) // 2
    sample = chunk[max(0, mid - 40): mid + 40].strip()

    for page in pages:
        if sample in page["text"]:
            return page["page_number"]

    sample_start = chunk[:60].strip()
    for page in pages:
        if sample_start in page["text"]:
            return page["page_number"]

    sentences = [s.strip() for s in chunk.split('.') if len(s.strip()) > 20]
    best_page = pages[0]["page_number"] if pages else 1
    best_score = 0

    for page in pages:
        score = sum(1 for s in sentences if s in page["text"])
        if score > best_score:
            best_score = score
            best_page = page["page_number"]

    return best_page


def process_document(file_path: str, filename: str, original_name: str = None) -> dict:
    """
    Proses PDF: ekstrak teks per halaman (dengan deteksi kolom) → chunking →
    deteksi halaman akurat → embedding → simpan
    """
    if original_name is None:
        original_name = filename

    # 1. Ekstrak teks per halaman
    pages = load_pages_from_pdf(file_path)
    if not pages:
        return {"status": "error", "message": "PDF tidak dapat dibaca (kemungkinan PDF berbasis gambar/scan)"}

    # 2. Gabungkan semua teks untuk chunking
    full_text = "\n\n".join([p["text"] for p in pages])

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n\n", "\n•", "\n-", "\n", ". ", " "]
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
        "original_name": original_name,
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
        "original_name": original_name,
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