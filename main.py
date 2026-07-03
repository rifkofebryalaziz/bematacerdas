from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api import documents, chat

app = FastAPI(
    title="MataCerdas RAG API",
    description="Backend RAG untuk chatbot kesehatan mata",
    version="1.0.0"
)

# CORS — izinkan request dari Next.js frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",   # Next.js dev
        "https://matacerdas.vercel.app",  # production (ganti sesuai domain)
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(documents.router)
app.include_router(chat.router)

@app.get("/")
def root():
    return {"status": "OK", "message": "MataCerdas RAG API berjalan"}

@app.get("/health")
def health():
    return {"status": "healthy"}