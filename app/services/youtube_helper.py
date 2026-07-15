"""
Helper untuk mencari video YouTube ASLI (bukan dari LLM) menggunakan
YouTube Data API v3.

SETUP YANG DIBUTUHKAN:
1. Buat API key di Google Cloud Console -> aktifkan "YouTube Data API v3"
2. Tambahkan ke .env kamu:
   YOUTUBE_API_KEY=isi_api_key_disini
3. Tambahkan ke app/core/config.py:
   YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")
"""
import requests
from app.core.config import YOUTUBE_API_KEY

YOUTUBE_SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"

# Channel-channel kesehatan mata yang kredibel (opsional, untuk prioritaskan
# hasil dari sumber terpercaya). Kosongkan list ini kalau tidak ingin dibatasi.
TRUSTED_CHANNEL_KEYWORDS = [
    "kemenkes", "rs mata", "dokter", "dr.", "spesialis mata", "healthline",
]


def search_youtube_video(query: str) -> dict | None:
    """
    Cari 1 video YouTube paling relevan untuk query tertentu.
    Return None kalau tidak ada hasil / API gagal (jangan sampai
    error di sini mematikan seluruh response chatbot).
    """
    print(f"[YOUTUBE DEBUG] search_youtube_video dipanggil dengan query: {query!r}", flush=True)  # <-- DEBUG

    if not YOUTUBE_API_KEY:
        print("[YOUTUBE DEBUG] YOUTUBE_API_KEY belum diset (None/kosong), lewati pencarian video.", flush=True)
        return None

    print(f"[YOUTUBE DEBUG] API key terbaca, panjang: {len(YOUTUBE_API_KEY)} karakter", flush=True)  # <-- DEBUG

    params = {
        "part": "snippet",
        "q": query,
        "type": "video",
        "maxResults": 5,
        "relevanceLanguage": "id",
        "safeSearch": "strict",
        "key": YOUTUBE_API_KEY,
    }

    try:
        resp = requests.get(YOUTUBE_SEARCH_URL, params=params, timeout=5)
        print(f"[YOUTUBE DEBUG] HTTP status code: {resp.status_code}", flush=True)  # <-- DEBUG
        resp.raise_for_status()
        items = resp.json().get("items", [])
        print(f"[YOUTUBE DEBUG] Jumlah item ditemukan: {len(items)}", flush=True)  # <-- DEBUG
    except Exception as e:
        print(f"[YOUTUBE DEBUG] YouTube API error: {e}", flush=True)
        try:
            print(f"[YOUTUBE DEBUG] Response body: {resp.text}", flush=True)  # <-- DEBUG, lihat pesan error dari Google
        except Exception:
            pass
        return None

    if not items:
        print("[YOUTUBE DEBUG] Tidak ada item hasil pencarian (query terlalu spesifik/tidak ketemu).", flush=True)
        return None

    # Prioritaskan channel yang kredibel kalau ada di top 5 hasil
    for item in items:
        channel_title = item["snippet"].get("channelTitle", "").lower()
        if any(kw in channel_title for kw in TRUSTED_CHANNEL_KEYWORDS):
            return _to_video_dict(item)

    # Kalau tidak ada yang match channel terpercaya, pakai hasil teratas
    return _to_video_dict(items[0])


def _to_video_dict(item: dict) -> dict:
    video_id = item["id"]["videoId"]
    title = item["snippet"]["title"]
    return {
        "title": title,
        "url": f"https://www.youtube.com/watch?v={video_id}",
    }