from pathlib import Path
from fastapi import APIRouter

from app.config import settings
from app.database import db
from app.models.schemas import HealthResponse
from app.services.embedding_service import embedding_service
from app.services.ollama_service import ollama_service
from app.services.vector_service import vector_service

router = APIRouter(tags=["Health"])


def _dir_size_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    total = 0
    for entry in path.rglob("*"):
        if entry.is_file():
            try:
                total += entry.stat().st_size
            except OSError:
                continue
    return total


@router.get("/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    db_ok, db_error = db.check_db_health()
    summary = (
        db.get_global_stats()
        if db_ok
        else {
            "total_documents": 0,
            "processed_documents": 0,
            "total_pages": 0,
            "processed_pages": 0,
            "max_total_pages": settings.MAX_TOTAL_PAGES,
            "remaining_pages": settings.MAX_TOTAL_PAGES,
            "total_chunks": 0,
            "storage_bytes": 0,
        }
    )
    total_users = db.count_users() if db_ok else 0
    sqlite_chunks = db.count_chunks() if db_ok else 0
    total_vectors = vector_service.total_vectors_all()
    vector_ready = vector_service.is_ready
    vector_consistent = vector_ready

    ollama_status = ollama_service.check_status()

    db_size = settings.database_path.stat().st_size if settings.database_path.exists() else 0
    uploads_size = _dir_size_bytes(settings.upload_dir)
    index_size = _dir_size_bytes(settings.index_dir)

    overall_status = "healthy"
    if not db_ok or not vector_ready:
        overall_status = "unhealthy"
    elif not ollama_status["available"] or not ollama_status["model_available"]:
        overall_status = "degraded"

    return HealthResponse(
        status=overall_status,
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        database_connected=db_ok,
        database_error=db_error,
        total_users=total_users,
        max_total_pages=settings.MAX_TOTAL_PAGES,
        max_file_size_mb=settings.MAX_FILE_SIZE_MB,
        chunk_size_tokens=settings.CHUNK_SIZE_TOKENS,
        chunk_overlap_tokens=settings.CHUNK_OVERLAP_TOKENS,
        top_k_results=settings.TOP_K_RESULTS,
        summary=summary,
        ollama=ollama_status,
        vector_store={
            "ready": vector_ready,
            "total_vectors": total_vectors,
            "sqlite_chunks": sqlite_chunks,
            "consistent": vector_consistent,
            "index_path": str(settings.index_dir),
            "error": vector_service.last_error,
        },
        embeddings={
            "model_name": embedding_service.model_name,
            "loaded": embedding_service.is_loaded,
            "dimension": embedding_service.dimension,
            "error": embedding_service.last_error,
        },
        storage={
            "storage_dir": str(settings.STORAGE_DIR),
            "upload_dir": str(settings.upload_dir),
            "index_dir": str(settings.index_dir),
            "database_path": str(settings.database_path),
            "database_size_bytes": db_size,
            "uploads_size_bytes": uploads_size,
            "index_size_bytes": index_size,
            "total_size_bytes": db_size + uploads_size + index_size,
        },
    )
