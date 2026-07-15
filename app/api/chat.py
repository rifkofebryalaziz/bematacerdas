from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional
from app.services.rag_service import strict_rag_answer, save_rating

router = APIRouter(prefix="/chat", tags=["Chat"])

class QuestionRequest(BaseModel):
    question: str
    chat_id: Optional[str] = None

class RatingRequest(BaseModel):
    message_id: str
    rating: str  # "up" atau "down"

@router.post("/")
def chat(req: QuestionRequest):
    """Kirim pertanyaan, dapatkan jawaban RAG"""
    result = strict_rag_answer(req.question, req.chat_id)
    return result

@router.post("/rating")
def rate_message(req: RatingRequest):
    """Simpan rating 👍/👎 untuk jawaban AI"""
    save_rating(req.message_id, req.rating)
    return {"status": "success"}