import os
import uuid
from fastapi import APIRouter, UploadFile, File, HTTPException
from app.core.config import UPLOAD_DIR
from app.services.document_service import process_document, delete_document, get_all_documents
from pydantic import BaseModel

router = APIRouter(prefix="/documents", tags=["Documents"])

class RenameRequest(BaseModel):
    original_name: str

@router.patch("/{document_id}")
def rename_document(document_id: str, req: RenameRequest):
    """Ubah nama tampilan dokumen"""
    from app.db.vector import supabase

    response = (
        supabase.table("documents")
        .update({"original_name": req.original_name})
        .eq("id", document_id)
        .execute()
    )

    if not response.data:
        raise HTTPException(status_code=404, detail="Dokumen tidak ditemukan")

    return {
        "status": "success",
        "message": "Nama dokumen berhasil diubah"
    }

@router.post("/upload")
async def upload_document(file: UploadFile = File(...)):
    """Upload dan proses PDF ke Supabase pgvector"""
    if not file.filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Hanya file PDF yang diizinkan")

    original_name = file.filename
    safe_filename = f"{uuid.uuid4()}.pdf"
    file_path = os.path.join(UPLOAD_DIR, safe_filename)

    with open(file_path, "wb") as f:
        f.write(await file.read())

    result = process_document(file_path, safe_filename, original_name)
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