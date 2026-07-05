import os
from langchain_community.embeddings import SentenceTransformerEmbeddings
from supabase import create_client
from app.core.config import SUPABASE_URL, SUPABASE_SERVICE_KEY, EMBEDDING_MODEL

# Embedding model
embedding = SentenceTransformerEmbeddings(model_name=EMBEDDING_MODEL)

# Supabase client
supabase = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)


def embed_text(text: str) -> list:
    """Konversi teks ke vektor"""
    return embedding.embed_query(text)


def save_chunks_to_supabase(chunks: list[str], document_id: str, filename: str):
    """Simpan chunks + embedding ke Supabase (tanpa page_number)"""
    records = []
    for i, chunk in enumerate(chunks):
        vector = embed_text(chunk)
        records.append({
            "document_id": document_id,
            "filename": filename,
            "chunk_index": i,
            "content": chunk,
            "embedding": vector,
        })
    supabase.table("document_chunks").insert(records).execute()


def save_chunks_to_supabase_with_pages(chunks_with_pages: list[dict], document_id: str, filename: str):
    """Simpan chunks + embedding + page_number ke Supabase"""
    records = []
    for i, chunk in enumerate(chunks_with_pages):
        vector = embed_text(chunk["content"])
        records.append({
            "document_id": document_id,
            "filename": filename,
            "chunk_index": i,
            "page_number": chunk["page_number"],
            "content": chunk["content"],
            "embedding": vector,
        })
    supabase.table("document_chunks").insert(records).execute()


def search_similar_chunks(question: str, top_k: int = 6) -> list[str]:
    """Cari chunks paling relevan (return teks saja)"""
    query_vector = embed_text(question)
    result = supabase.rpc("match_chunks", {
        "query_embedding": query_vector,
        "match_count": top_k,
    }).execute()

    if result.data:
        return [row["content"] for row in result.data]
    return []


def search_similar_chunks_with_sources(question: str, top_k: int = 8) -> list[dict]:
    query_vector = embed_text(question)

    # Tahap 1: ambil kandidat lebih banyak untuk deteksi dokumen paling relevan
    result = supabase.rpc("match_chunks", {
        "query_embedding": query_vector,
        "match_count": max(top_k * 3, 12),
    }).execute()

    if not result.data:
        return []

    # Tahap 2: kelompokkan skor per document_id, cari dokumen dengan skor rata-rata/maks tertinggi
    from collections import defaultdict
    doc_scores = defaultdict(list)
    for row in result.data:
        doc_scores[row["document_id"]].append(row["similarity"])

    best_doc_id = max(doc_scores, key=lambda d: max(doc_scores[d]))

    # Tahap 3: ambil semua chunk top dari dokumen terbaik itu saja
    chunks_from_best_doc = [r for r in result.data if r["document_id"] == best_doc_id][:top_k]

    return [
        {
            "content": row["content"],
            "filename": row["filename"],
            "chunk_index": row["chunk_index"],
            "page_number": row.get("page_number"),
            "similarity": row.get("similarity", 0),
        }
        for row in chunks_from_best_doc
    ]