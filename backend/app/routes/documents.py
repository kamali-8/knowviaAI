import re
import uuid
from pathlib import Path
from typing import Any
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.config import settings
from app.database import db
from app.models.schemas import (
    DocumentDeleteResponse,
    DocumentListResponse,
    DocumentProcessResponse,
    DocumentUploadResponse,
)
from app.services import chunk_service, pdf_service
from app.services.auth_service import get_current_user
from app.services.embedding_service import EmbeddingError, embedding_service
from app.services.pdf_service import PDFProcessingError
from app.services.vector_service import VectorStoreError, vector_service

router = APIRouter(prefix="/documents", tags=["Documents"])


def _sanitize_filename(filename: str) -> str:
    base_name = Path(filename).name.strip() or "document.pdf"
    cleaned = re.sub(r"[^A-Za-z0-9._\- ]+", "_", base_name).strip()
    if not cleaned.lower().endswith(".pdf"):
        cleaned = f"{cleaned}.pdf"
    return cleaned


def _safe_remove_file(file_path: Path) -> None:
    try:
        if file_path.exists():
            file_path.unlink()
    except OSError:
        pass


@router.get("", response_model=DocumentListResponse)
def list_documents(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> DocumentListResponse:
    user_id = current_user["id"]
    documents = db.list_documents(user_id)
    summary = db.get_workspace_stats(user_id)
    return DocumentListResponse(documents=documents, summary=summary)


@router.post("/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> DocumentUploadResponse:
    settings.ensure_storage_dirs()
    user_id = current_user["id"]

    original_name = (file.filename or "").strip()
    if not original_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No filename provided. Please select a PDF file to upload.",
        )

    if not original_name.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files (.pdf) are supported.",
        )

    content = await file.read()
    await file.close()

    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded file is empty (0 bytes).",
        )

    file_size = len(content)
    if file_size > settings.max_file_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=(
                f"File exceeds the maximum allowed upload size of {settings.MAX_FILE_SIZE_MB} MB."
            ),
        )

    if not content.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid PDF file format. The uploaded file does not have a valid PDF header.",
        )

    document_id = uuid.uuid4().hex
    safe_name = _sanitize_filename(original_name)
    stored_filename = f"{user_id}_{document_id}_{safe_name}"
    file_path = settings.upload_dir / stored_filename

    try:
        file_path.write_bytes(content)
    except OSError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to save uploaded PDF to storage: {exc}",
        ) from exc

    try:
        page_count = pdf_service.validate_pdf_and_count_pages(file_path)
    except PDFProcessingError as exc:
        _safe_remove_file(file_path)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    # Enforce per-user workspace page limit
    current_stats = db.get_workspace_stats(user_id)
    current_pages = current_stats["total_pages"]
    max_pages = settings.MAX_TOTAL_PAGES
    if current_pages + page_count > max_pages:
        _safe_remove_file(file_path)
        remaining = max(0, max_pages - current_pages)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Page limit exceeded. This PDF has {page_count} page(s), "
                f"but only {remaining} page(s) remain out of your {max_pages}-page limit."
            ),
        )

    document = db.create_document(
        document_id=document_id,
        user_id=user_id,
        filename=safe_name,
        file_path=str(file_path),
        file_size_bytes=file_size,
        page_count=page_count,
        status="uploaded",
        status_message="Uploaded and ready for processing.",
    )
    summary = db.get_workspace_stats(user_id)
    return DocumentUploadResponse(
        document=document,
        summary=summary,
        message=f"'{safe_name}' uploaded successfully ({page_count} page(s)).",
    )


@router.post("/{document_id}/process", response_model=DocumentProcessResponse)
def process_document(
    document_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> DocumentProcessResponse:
    user_id = current_user["id"]
    document = db.get_document(document_id, user_id)
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    file_path = Path(document["file_path"])
    if not file_path.exists():
        db.update_document_status(
            document_id,
            user_id,
            status="failed",
            status_message="PDF file is missing from storage.",
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="PDF file is missing from storage.",
        )

    if not vector_service.is_ready:
        error_msg = vector_service.last_error or "FAISS vector store is not initialized."
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=error_msg,
        )

    # Clear existing chunks/vectors if re-processing
    old_faiss_ids = db.get_document_faiss_ids(document_id, user_id)
    if old_faiss_ids:
        try:
            vector_service.remove_vectors(user_id, old_faiss_ids)
        except VectorStoreError as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=str(exc),
            ) from exc
        db.delete_chunks_for_document(document_id, user_id)

    db.update_document_status(
        document_id,
        user_id,
        status="processing",
        status_message="Extracting text and building search index...",
        chunk_count=0,
        empty_pages=0,
        scanned_pages=0,
    )

    try:
        extracted = pdf_service.extract_pages(file_path)
    except PDFProcessingError as exc:
        db.update_document_status(
            document_id,
            user_id,
            status="failed",
            status_message=str(exc),
            chunk_count=0,
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    warnings: list[str] = []
    if extracted.empty_pages > 0:
        warnings.append(
            f"{extracted.empty_pages} empty page(s) contained no text and were skipped."
        )
    if extracted.scanned_pages > 0:
        warnings.append(
            f"{extracted.scanned_pages} page(s) appear to be scanned images with minimal selectable text. "
            "OCR is not supported, so those pages could not be fully indexed."
        )

    chunks = chunk_service.chunk_document_pages(
        document_id=document_id,
        filename=document["filename"],
        pages=extracted.pages,
    )
    if not chunks:
        msg = (
            "No usable text chunks could be created from this PDF. "
            "It may contain only scanned images or blank pages."
        )
        db.update_document_status(
            document_id,
            user_id,
            status="failed",
            status_message=msg,
            chunk_count=0,
            empty_pages=extracted.empty_pages,
            scanned_pages=extracted.scanned_pages,
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=msg,
        )

    try:
        chunk_texts = [chunk["chunk_text"] for chunk in chunks]
        embeddings = embedding_service.embed_texts(chunk_texts)
    except EmbeddingError as exc:
        db.update_document_status(
            document_id,
            user_id,
            status="failed",
            status_message=str(exc),
            chunk_count=0,
            empty_pages=extracted.empty_pages,
            scanned_pages=extracted.scanned_pages,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc

    inserted_faiss_ids: list[int] = []
    try:
        inserted_faiss_ids = db.insert_chunks_with_faiss_ids(document_id, chunks)
        vector_service.add_vectors(user_id, inserted_faiss_ids, embeddings)
    except VectorStoreError as exc:
        db.delete_chunks_for_document(document_id, user_id)
        db.update_document_status(
            document_id,
            user_id,
            status="failed",
            status_message=str(exc),
            chunk_count=0,
            empty_pages=extracted.empty_pages,
            scanned_pages=extracted.scanned_pages,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        if inserted_faiss_ids:
            try:
                vector_service.remove_vectors(user_id, inserted_faiss_ids)
            except Exception:
                pass
        db.delete_chunks_for_document(document_id, user_id)
        msg = f"Failed to persist document chunks: {exc}"
        db.update_document_status(
            document_id,
            user_id,
            status="failed",
            status_message=msg,
            chunk_count=0,
            empty_pages=extracted.empty_pages,
            scanned_pages=extracted.scanned_pages,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=msg,
        ) from exc

    final_status = "processed_with_warnings" if warnings else "processed"
    status_message = (
        " ".join(warnings)
        if warnings
        else f"Indexed {len(chunks)} chunk(s) across {extracted.extractable_pages} page(s)."
    )

    updated_doc = db.update_document_status(
        document_id,
        user_id,
        status=final_status,
        status_message=status_message,
        chunk_count=len(chunks),
        empty_pages=extracted.empty_pages,
        scanned_pages=extracted.scanned_pages,
    )
    summary = db.get_workspace_stats(user_id)
    return DocumentProcessResponse(
        document=updated_doc,
        summary=summary,
        chunks_created=len(chunks),
        warnings=warnings,
        message=f"'{document['filename']}' processed successfully ({len(chunks)} chunks indexed).",
    )


@router.delete("/{document_id}", response_model=DocumentDeleteResponse)
def delete_document(
    document_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> DocumentDeleteResponse:
    user_id = current_user["id"]
    document = db.get_document(document_id, user_id)
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    faiss_ids = db.get_document_faiss_ids(document_id, user_id)
    removed_vectors = 0
    if faiss_ids:
        try:
            removed_vectors = vector_service.remove_vectors(user_id, faiss_ids)
        except VectorStoreError as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Could not update search index while deleting document: {exc}",
            ) from exc

    db.delete_document(document_id, user_id)
    _safe_remove_file(Path(document["file_path"]))

    summary = db.get_workspace_stats(user_id)
    return DocumentDeleteResponse(
        deleted_document_id=document_id,
        removed_vectors=removed_vectors,
        summary=summary,
        message=f"'{document['filename']}' and its indexed data were deleted.",
    )
