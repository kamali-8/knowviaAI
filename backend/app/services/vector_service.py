import os
import threading
from pathlib import Path
from typing import Optional
import faiss
import numpy as np

from app.config import settings
from app.services.embedding_service import DEFAULT_EMBEDDING_DIMENSION


class VectorStoreError(Exception):
    """Raised when FAISS index loading, updating, or searching fails."""


class VectorService:
    """
    Manages isolated per-user FAISS indexes on disk (`storage/indexes/user_<id>.index`).
    Each user's vectors are physically separated so one profile can never retrieve
    another profile's document chunks.
    """

    def __init__(self, index_dir: Path, dimension: int = DEFAULT_EMBEDDING_DIMENSION) -> None:
        self.index_dir = index_dir
        self.dimension = dimension
        self._lock = threading.Lock()
        self._indexes: dict[str, faiss.Index] = {}
        self._ready = False
        self._last_error: Optional[str] = None

    def _create_empty_index(self) -> faiss.Index:
        base_index = faiss.IndexFlatIP(self.dimension)
        return faiss.IndexIDMap2(base_index)

    def _user_index_path(self, user_id: str) -> Path:
        return settings.user_faiss_index_path(user_id)

    def initialize(self) -> None:
        settings.ensure_storage_dirs()
        with self._lock:
            self._ready = True
            self._last_error = None

    def _load_or_create_locked(self, user_id: str) -> faiss.Index:
        existing = self._indexes.get(user_id)
        if existing is not None:
            return existing

        index_path = self._user_index_path(user_id)
        if index_path.exists():
            try:
                loaded = faiss.read_index(str(index_path))
                if loaded.d != self.dimension:
                    raise VectorStoreError(
                        f"FAISS index dimension mismatch: expected {self.dimension}, got {loaded.d}."
                    )
                self._indexes[user_id] = loaded
                self._last_error = None
                return loaded
            except Exception as exc:
                self._last_error = f"Failed to load FAISS index for user '{user_id}': {exc}"
                raise VectorStoreError(self._last_error) from exc

        fresh = self._create_empty_index()
        self._indexes[user_id] = fresh
        self._persist_locked(user_id, fresh)
        return fresh

    def _persist_locked(self, user_id: str, index: faiss.Index) -> None:
        settings.ensure_storage_dirs()
        index_path = self._user_index_path(user_id)
        tmp_path = index_path.with_suffix(".index.tmp")
        try:
            faiss.write_index(index, str(tmp_path))
            os.replace(str(tmp_path), str(index_path))
        except Exception as exc:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
            self._last_error = f"Failed to persist FAISS index: {exc}"
            raise VectorStoreError(self._last_error) from exc

    @property
    def is_ready(self) -> bool:
        return self._ready and self._last_error is None

    @property
    def last_error(self) -> Optional[str]:
        return self._last_error

    def total_vectors(self, user_id: str) -> int:
        with self._lock:
            index = self._load_or_create_locked(user_id)
            return int(index.ntotal)

    def total_vectors_all(self) -> int:
        """Count vectors across all per-user FAISS index files for /health."""
        settings.ensure_storage_dirs()
        total = 0
        with self._lock:
            seen: set[str] = set()
            for uid, idx in self._indexes.items():
                total += int(idx.ntotal)
                seen.add(uid)
            for path in self.index_dir.glob("user_*.index"):
                uid = path.stem.removeprefix("user_")
                if uid in seen:
                    continue
                try:
                    idx = faiss.read_index(str(path))
                    total += int(idx.ntotal)
                except Exception:
                    continue
        return total

    def add_vectors(self, user_id: str, faiss_ids: list[int], vectors: np.ndarray) -> None:
        if not faiss_ids:
            return
        if len(faiss_ids) != vectors.shape[0]:
            raise VectorStoreError(
                "Mismatch between number of chunk IDs and embedding vectors."
            )
        arr = np.ascontiguousarray(vectors, dtype=np.float32)
        if arr.shape[1] != self.dimension:
            raise VectorStoreError(
                f"Embedding dimension mismatch: expected {self.dimension}, got {arr.shape[1]}."
            )
        ids_arr = np.ascontiguousarray(faiss_ids, dtype=np.int64)

        with self._lock:
            index = self._load_or_create_locked(user_id)
            try:
                index.add_with_ids(arr, ids_arr)
                self._persist_locked(user_id, index)
                self._last_error = None
            except VectorStoreError:
                raise
            except Exception as exc:
                self._last_error = f"Failed to add vectors to FAISS index: {exc}"
                raise VectorStoreError(self._last_error) from exc

    def remove_vectors(self, user_id: str, faiss_ids: list[int]) -> int:
        if not faiss_ids:
            return 0
        ids_arr = np.ascontiguousarray(faiss_ids, dtype=np.int64)
        with self._lock:
            index = self._load_or_create_locked(user_id)
            try:
                removed = int(index.remove_ids(ids_arr))
                self._persist_locked(user_id, index)
                self._last_error = None
                return removed
            except VectorStoreError:
                raise
            except Exception as exc:
                self._last_error = f"Failed to remove vectors from FAISS index: {exc}"
                raise VectorStoreError(self._last_error) from exc

    def search(self, user_id: str, query_vector: np.ndarray, top_k: int) -> list[tuple[int, float]]:
        arr = np.ascontiguousarray(query_vector, dtype=np.float32)
        if arr.ndim == 1:
            arr = arr.reshape(1, -1)

        with self._lock:
            index = self._load_or_create_locked(user_id)
            if index.ntotal == 0:
                return []
            k = min(max(1, top_k), int(index.ntotal))
            try:
                scores, ids = index.search(arr, k)
            except Exception as exc:
                raise VectorStoreError(f"FAISS similarity search failed: {exc}") from exc

        results: list[tuple[int, float]] = []
        for faiss_id, score in zip(ids[0].tolist(), scores[0].tolist()):
            if faiss_id == -1:
                continue
            results.append((int(faiss_id), float(score)))
        return results


vector_service = VectorService(settings.index_dir, DEFAULT_EMBEDDING_DIMENSION)
