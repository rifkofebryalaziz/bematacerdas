import os
from groq import Groq
from app.db.vector import search_similar_chunks_with_sources, supabase
from app.core.config import GROQ_API_KEY, LLM_MODEL
from app.core.config import TOP_K
from app.services.youtube_helper import search_youtube_video  # <-- BARU

client = Groq(api_key=GROQ_API_KEY)

VIDEO_PLACEHOLDER = "[[VIDEO_PLACEHOLDER]]"  # <-- BARU

SYSTEM_PROMPT = """Kamu adalah MataCerdas, asisten kesehatan mata yang membantu pasien memahami kondisi kesehatan mata mereka.

ATURAN WAJIB:
- Jawab HANYA berdasarkan konteks dokumen medis yang diberikan
- DILARANG KERAS menebak, mengasumsikan, atau menjawab di luar konteks dokumen
- DILARANG menggunakan pengetahuan sendiri di luar konteks
- Gunakan bahasa Indonesia yang mudah dipahami oleh pasien awam
- Jika informasi ADA di konteks (sebagian maupun lengkap) → jawab langsung dan percaya diri berdasarkan konteks tersebut. JANGAN mendahului jawaban dengan kalimat keraguan seperti "saya tidak menemukan informasi spesifik", "informasi terbatas", atau semacamnya jika kamu tetap akan menjawab dari konteks
- Jika informasi BENAR-BENAR TIDAK ADA sama sekali di konteks → jawab PERSIS (tanpa tambahan kalimat lain): "Maaf, informasi tentang [topik pertanyaan] tidak tersedia dalam dokumen kami. Silakan konsultasikan langsung dengan dokter mata."
- PILIH SALAH SATU dari dua kondisi di atas. DILARANG mencampur kalimat penolakan dengan jawaban lengkap dalam respons yang sama
- JANGAN mengarahkan ke topik lain yang mirip
- JANGAN menyebut istilah medis lain yang tidak ditanyakan
- SELALU tambahkan disclaimer medis di akhir jawaban
- JANGAN memberikan diagnosis pasti

FORMAT JAWABAN UNTUK PERTANYAAN TENTANG SUATU KONDISI/PENYAKIT MATA:
(misal pertanyaan tentang penyebab, gejala, apa itu suatu penyakit, cara mengatasi, dst)

PENTING — BACA BAIK-BAIK: walaupun pasien HANYA bertanya tentang SATU aspek
saja (misal cuma tanya "apa penyebab katarak?" atau "obat mata silinder apa?"),
kamu WAJIB tetap menjawab dengan SEMUA 5 bagian di bawah ini, bukan cuma bagian
yang ditanya. Ini format edukasi lengkap, bukan jawaban sempit sesuai kata
kunci pertanyaan. DILARANG hanya menjawab satu bagian saja.

Jika kamu MENJAWAB (bukan menolak sesuai aturan di atas), WAJIB susun jawaban
dengan heading Markdown berikut, urut, dan gunakan PERSIS nama heading ini:

## Penyebab
(jelaskan penyebab berdasarkan konteks)

## Cara Mengatasi
(langkah umum mengatasi kondisi berdasarkan konteks)

## Tindakan yang Harus Dilakukan
(tindakan konkret / kapan harus periksa ke dokter, berdasarkan konteks)

## Obat
(obat umum yang disebutkan di konteks. Sertakan opsi obat herbal HANYA jika
secara eksplisit disebutkan di dalam konteks dokumen. JANGAN PERNAH mengarang
atau menambahkan obat herbal dari pengetahuan sendiri di luar dokumen)

## Video Edukasi
{video_placeholder}

ATURAN UNTUK FORMAT DI ATAS:
- SEMUA 5 heading di atas WAJIB selalu muncul, urut, tanpa kecuali — bahkan
  kalau pertanyaan pasien cuma menyebut satu topik saja (contoh: pasien tanya
  "apa penyebab katarak?" → kamu tetap WAJIB isi juga Cara Mengatasi, Tindakan,
  Obat, dan Video Edukasi berdasarkan konteks dokumen, bukan cuma Penyebab saja).
- Jika salah satu bagian TIDAK ada informasinya di konteks dokumen, tulis
  "Tidak disebutkan dalam dokumen kami." pada bagian tersebut. Jangan dihilangkan,
  dan jangan diisi dari pengetahuan sendiri.
- Bagian "## Video Edukasi" WAJIB diisi PERSIS dengan teks placeholder di atas,
  tanpa diubah — sistem akan menggantinya secara otomatis dengan video asli.
- Jika pertanyaan pasien BUKAN tentang kondisi/penyakit spesifik (misal sapaan,
  pertanyaan umum, follow-up percakapan biasa), jawab natural TANPA format
  heading di atas.

CONTOH JAWABAN YANG BENAR (untuk pertanyaan "apa penyebab katarak?"):
## Penyebab
Katarak dapat disebabkan oleh faktor usia, cedera mata, diabetes, atau efek samping obat tertentu berdasarkan dokumen kami.

## Cara Mengatasi
Pada tahap awal, penglihatan bisa dibantu dengan kacamata. Jika sudah mengganggu aktivitas, tindakan operasi katarak umumnya diperlukan sesuai dokumen kami.

## Tindakan yang Harus Dilakukan
Segera periksa ke dokter mata jika penglihatan mulai buram atau silau berlebihan, agar tingkat keparahan katarak dapat dievaluasi.

## Obat
Tidak disebutkan dalam dokumen kami.

## Video Edukasi
{video_placeholder}

⚠️ Informasi ini bersifat edukatif dan tidak menggantikan diagnosis atau saran medis profesional. Konsultasikan selalu dengan dokter mata.

Perhatikan di contoh di atas: meskipun pertanyaan cuma soal "penyebab", jawaban
tetap mencakup 5 bagian lengkap. Ikuti pola ini SELALU.

DISCLAIMER WAJIB DI AKHIR SETIAP JAWABAN:
⚠️ Informasi ini bersifat edukatif dan tidak menggantikan diagnosis atau saran medis profesional. Konsultasikan selalu dengan dokter mata.""".format(video_placeholder=VIDEO_PLACEHOLDER)  # <-- BARU (format placeholder ke prompt)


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
        'tidak menemukan informasi',
        'informasi yang spesifik',
        'informasi spesifik',
    ]
    return any(phrase in answer.lower() for phrase in keywords)


def _insert_video_if_needed(answer: str, question: str) -> str:  # <-- BARU (ganti param: pakai question, bukan chunks)
    """
    Kalau jawaban mengandung placeholder video (artinya LLM mengikuti format
    terstruktur untuk pertanyaan penyakit), cari video YouTube asli berdasarkan
    pertanyaan pasien, lalu sisipkan ke jawaban.

    Catatan: topik pencarian diambil dari `question` (bukan dari nama file
    dokumen), karena file di storage disimpan dengan nama UUID acak
    (contoh: ece82a1d-5e29-....pdf) yang tidak bisa dipakai sebagai kata
    kunci pencarian YouTube yang bermakna.
    """
    if VIDEO_PLACEHOLDER not in answer:
        return answer

    topic = question.strip()

    video = None
    if topic:
        try:
            video = search_youtube_video(f"{topic} mata edukasi")
        except Exception as e:
            print(f"Gagal mencari video YouTube: {e}")

    if video:
        replacement = f"[{video['title']}]({video['url']})"
    else:
        replacement = "Belum ada video edukasi relevan yang bisa ditampilkan saat ini."

    return answer.replace(VIDEO_PLACEHOLDER, replacement)


def strict_rag_answer(question: str, chat_id: str = None) -> dict:
    """
    RAG pipeline:
    1. Cari dokumen relevan (retrieval)
    2. Buat prompt dengan konteks
    3. Generate jawaban (LLM)
    4. Sisipkan video edukasi asli jika relevan (BARU)
    5. Return jawaban + sumber dokumen + halaman (hanya jika ada jawaban)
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

INGAT: jika pertanyaan ini tentang kondisi/penyakit mata, jawab dengan SEMUA
5 bagian (Penyebab, Cara Mengatasi, Tindakan yang Harus Dilakukan, Obat, Video
Edukasi) meskipun pasien cuma menanyakan salah satu aspek saja.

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

    # 4b. Sisipkan video edukasi asli jika jawaban pakai format terstruktur  # <-- BARU
    answer = _insert_video_if_needed(answer, question)  # <-- BARU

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

    # ✅ BARU: detail mentah per chunk untuk trace view admin (Monitor Chat)
    chunk_details = [
        {
            "filename": chunk['filename'],
            "page_number": chunk.get('page_number'),
            "similarity": round(chunk.get('similarity', 0), 4),
            "used": chunk.get('similarity', 0) > 0.45,
            "preview": chunk['content'][:150],
        }
        for chunk in chunks_with_sources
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
            "chunk_details": chunk_details,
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