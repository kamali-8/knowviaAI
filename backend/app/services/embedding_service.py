import threading
from typing import Optional
import numpy as np

from app.config import settings

# Default embedding dimension for all-MiniLM-L6-v2
DEFAULT_EMBEDDING_DIMENSION = 384


class EmbeddingError(Exception):
    """Raised when local embedding generation fails."""


class EmbeddingService:
    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self._model = None
        self._lock = threading.Lock()
        self._dimension = DEFAULT_EMBEDDING_DIMENSION
        self._last_error: Optional[str] = None

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    @property
    def dimension(self) -> int:
        return self._dimension

    @property
    def last_error(self) -> Optional[str]:
        return self._last_error

    def _load_model(self):
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is not None:
                return self._model
            try:
                from sentence_transformers import SentenceTransformer

                model = SentenceTransformer(self.model_name, device="cpu")
                dim = model.get_sentence_embedding_dimension()
                if dim:
                    self._dimension = int(dim)
                self._model = model
                self._last_error = None
                return self._model
            except Exception as exc:
                self._last_error = (
                    f"Failed to load local embedding model '{self.model_name}': {exc}"
                )
                raise EmbeddingError(self._last_error) from exc

    def warmup(self) -> None:
        """Pre-load the local embedding model into memory."""
        self._load_model()

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, self._dimension), dtype=np.float32)

        model = self._load_model()
        try:
            vectors = model.encode(
                texts,
                batch_size=64,
                show_progress_bar=False,
                normalize_embeddings=True,
                convert_to_numpy=True,
            )
            arr = np.asarray(vectors, dtype=np.float32)
            if arr.ndim == 1:
                arr = arr.reshape(1, -1)
            return arr
        except Exception as exc:
            self._last_error = f"Embedding generation failed: {exc}"
            raise EmbeddingError(self._last_error) from exc

    def embed_query(self, query: str) -> np.ndarray:
        cleaned = query.strip()
        if not cleaned:
            raise EmbeddingError("Cannot generate embedding for an empty question.")
        return self.embed_texts([cleaned])


embedding_service = EmbeddingService(settings.EMBEDDING_MODEL)
