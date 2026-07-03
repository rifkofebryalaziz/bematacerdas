from fastapi import APIRouter
from pydantic import BaseModel
from app.services.rag_service import answer_question

router = APIRouter()

class QuestionRequest(BaseModel):
    question: str

@router.post("/chat")
def chat(req: QuestionRequest):
    answer = answer_question(req.question)
    return {"answer": answer}
