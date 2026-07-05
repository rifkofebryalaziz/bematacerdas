import os
from groq import Groq
from app.db.vector import search_similar_chunks_with_sources, supabase
from app.core.config import GROQ_API_KEY, LLM_MODEL
from app.core.config import TOP_K

client = Groq(api_key=GROQ_API_KEY)

SYSTEM_PROMPT = """Kamu adalah MataCerdas, asisten kesehatan mata yang membantu pasien memahami kondisi kesehatan mata mereka.

ATURAN WAJIB:
- Jawab HANYA berdasarkan konteks dokumen medis yang diberikan
- DILARANG KERAS menebak, mengasumsikan, atau menjawab di luar konteks dokumen
- DILARANG menggunakan pengetahuan sendiri di luar konteks
- Gunakan bahasa Indonesia yang mudah dipahami oleh pasien awam
- Jika informasi tidak ada di konteks → jawab PERSIS: "Maaf, informasi tentang [topik pertanyaan] tidak tersedia dalam dokumen kami. Silakan konsultasikan langsung dengan dokter mata."
- JANGAN mengarahkan ke topik lain yang mirip
- JANGAN menyebut istilah medis lain yang tidak ditanyakan
- SELALU tambahkan disclaimer medis di akhir jawaban
- JANGAN memberikan diagnosis pasti

DISCLAIMER WAJIB DI AKHIR SETIAP JAWABAN:
⚠️ Informasi ini bersifat edukatif dan tidak menggantikan diagnosis atau saran medis profesional. Konsultasikan selalu dengan dokter mata."""


def format_pages(pages: list) -> str:
    """Format list halaman menjadi range, contoh: [3,4,5,7] → 'hlm. 3-5, 7'"""
    if not pages:
        return '?'

    sorted_pages = sorted(set(p for p in pages if p is not None))
    if not sorted_pages:
        return '?'

    ranges = []
    start = sorted_pages[0]
    end = sorted_pages[0]

    for page in sorted_pages[1:]:
        if page == end + 1:
            end = page
        else:
            ranges.append(f"{start}-{end}" if start != end else str(start))
            start = page
            end = page
    ranges.append(f"{start}-{end}" if start != end else str(start))

    return "hlm. " + ", ".join(ranges)


def is_not_found_answer(answer: str) -> bool:
    """Cek apakah jawaban adalah penolakan/tidak ditemukan"""
    keywords = [
        'tidak tersedia',
        'tidak ditemukan',
        'tidak ada informasi',
        'maaf, informasi',
        'belum ada dokumen',
    ]
    return any(phrase in answer.lower() for phrase in keywords)


def strict_rag_answer(question: str, chat_id: str = None) -> dict:
    """
    RAG pipeline:
    1. Cari dokumen relevan (retrieval)
    2. Buat prompt dengan konteks
    3. Generate jawaban (LLM)
    4. Return jawaban + sumber dokumen + halaman (hanya jika ada jawaban)
    """

    # 1. Retrieval
    chunks_with_sources = search_similar_chunks_with_sources(question, top_k=TOP_K if TOP_K > 4 else 8)

    if not chunks_with_sources:
        return {
            "answer": "Maaf, belum ada dokumen medis yang tersedia. Silakan tunggu admin menambahkan dokumen.",
            "sources_found": False,
            "chunks_used": 0,
            "sources": [],
        }

    # 2. Buat prompt dengan konteks
    context_parts = []
    for i, chunk in enumerate(chunks_with_sources):
        page = chunk.get('page_number', '?')
        context_parts.append(
            f"[Sumber {i+1}: {chunk['filename']}, Halaman {page}]\n{chunk['content']}"
        )

    context = "\n\n---\n\n".join(context_parts)
    full_prompt = f"""KONTEKS DOKUMEN MEDIS:
{context}

PERTANYAAN PASIEN:
{question}

JAWABAN (berdasarkan konteks di atas):"""

    # 3. Generate jawaban
    response = client.chat.completions.create(
        model=LLM_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": full_prompt}
        ],
        temperature=0,
        max_tokens=1024,
    )
    answer = response.choices[0].message.content.strip()

    # 4. Jika jawaban adalah "tidak tersedia", jangan tampilkan sumber
    if is_not_found_answer(answer):
        return {
            "answer": answer,
            "sources_found": False,
            "chunks_used": len(chunks_with_sources),
            "sources": [],
        }

    # 5. Gabungkan halaman per file — hanya chunks dengan similarity tinggi
    from collections import defaultdict
    file_pages = defaultdict(list)
    for chunk in chunks_with_sources:
        if chunk.get('similarity', 0) > 0.45:
            filename = chunk['filename']
            page = chunk.get('page_number')
            if page is not None:
                file_pages[filename].append(page)

    # Fallback jika tidak ada yang lolos threshold
    if not file_pages:
        for chunk in chunks_with_sources[:2]:
            filename = chunk['filename']
            page = chunk.get('page_number')
            if page is not None:
                file_pages[filename].append(page)

    sources = [
        {
            "filename": filename,
            "pages": format_pages(pages),
        }
        for filename, pages in file_pages.items()
    ]

    # Update reference_count untuk setiap dokumen yang dirujuk
    for filename in file_pages.keys():
        try:
            supabase.rpc("increment_reference_count", {"doc_filename": filename}).execute()
        except Exception as e:
            print(f"Gagal update reference_count untuk {filename}: {e}")

    return {
        "answer": answer,
        "sources_found": True,
        "chunks_used": len(chunks_with_sources),
        "sources": sources,
    }


def save_rating(message_id: str, rating: str):
    """Simpan rating 👍/👎 ke Supabase"""
    supabase.table("chat_ratings").upsert({
        "message_id": message_id,
        "rating": rating,
    }).execute()


def get_rating_stats() -> dict:
    """Ambil statistik rating untuk dashboard admin"""
    result = supabase.table("chat_ratings").select("rating").execute()
    ratings = result.data or []

    total = len(ratings)
    up = sum(1 for r in ratings if r["rating"] == "up")
    down = total - up
    percentage = round((up / total) * 100) if total > 0 else 0

    return {
        "total": total,
        "up": up,
        "down": down,
        "percentage": percentage,
    }