import os
from dotenv import load_dotenv

load_dotenv()

# LLM
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

# YouTube Data API (untuk video edukasi di jawaban chatbot)
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")

# Supabase
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY")  # service_role key untuk backend

# Direktori
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
UPLOAD_DIR = os.path.join(BASE_DIR, "storage", "uploads")

os.makedirs(UPLOAD_DIR, exist_ok=True)

# RAG Config
CHUNK_SIZE = 900
CHUNK_OVERLAP = 200
TOP_K = 4
LLM_MODEL = "llama-3.1-8b-instant"
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"