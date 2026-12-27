from contextlib import asynccontextmanager
import logging
import threading
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import db
from app.routes import auth, chat, documents, health
from app.services.embedding_service import EmbeddingError, embedding_service
from app.services.vector_service import vector_service

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("knowvia")


def _warmup_embeddings() -> None:
    try:
        embedding_service.warmup()
        logger.info("Embedding model '%s' pre-loaded.", embedding_service.model_name)
    except EmbeddingError as exc:
        logger.warning("Embedding model warmup skipped: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.ensure_storage_dirs()
    db.init_db()
    # Ensure persistent auth secret exists on disk if not provided via env
    _ = settings.auth_secret
    logger.info("SQLite database initialized at %s", settings.database_path)

    vector_service.initialize()
    logger.info("Per-user FAISS index directory ready at %s", settings.index_dir)

    threading.Thread(target=_warmup_embeddings, daemon=True).start()

    yield


app = FastAPI(
    title=f"{settings.APP_NAME} API",
    description="Multi-profile PDF Retrieval-Augmented Generation (RAG) backend.",
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(chat.router)


@app.get("/", tags=["Root"])
def root() -> dict[str, str]:
    return {
        "app": settings.APP_NAME,
        "tagline": "Turn Documents into Intelligence.",
        "version": settings.APP_VERSION,
        "docs": "/docs",
    }
