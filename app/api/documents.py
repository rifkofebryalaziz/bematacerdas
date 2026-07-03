import os
from fastapi import APIRouter, UploadFile, File, HTTPException
from app.core.config import UPLOAD_DIR
from app.services.document_service import process_document, delete_document, get_all_documents

router = APIRouter(prefix="/documents", tags=["Documents"])

@router.post("/upload")
async def upload_document(file: UploadFile = File(...)):
    """Upload dan proses PDF ke Supabase pgvector"""
    if not file.filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Hanya file PDF yang diizinkan")

    file_path = os.path.join(UPLOAD_DIR, file.filename)

    with open(file_path, "wb") as f:
        f.write(await file.read())

    result = process_document(file_path, file.filename)

    if result["status"] == "error":
        raise HTTPException(status_code=422, detail=result["message"])

    return result

@router.get("/")
def list_documents():
    """Ambil semua dokumen (untuk admin dashboard)"""
    return get_all_documents()

@router.delete("/{document_id}")
def remove_document(document_id: str):
    """Hapus dokumen dan semua chunks-nya"""
    delete_document(document_id)
    return {"status": "success", "message": "Dokumen berhasil dihapus"}