from pathlib import Path
import os
import secrets
from dotenv import load_dotenv

# Resolve project root: backend/app/config.py -> backend -> project root
BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

# Load root .env first, then backend/.env (backend/.env overrides root if present)
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(BACKEND_DIR / ".env", override=True)


def _get_int(key: str, default: int) -> int:
    raw = os.getenv(key)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def _get_float(key: str, default: float) -> float:
    raw = os.getenv(key)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw.strip())
    except ValueError:
        return default


class Settings:
    APP_NAME: str = os.getenv("APP_NAME", "KNOWVIA AI")
    APP_VERSION: str = os.getenv("APP_VERSION", "1.0.0")

    # Workspace & Upload limits (per user profile)
    MAX_TOTAL_PAGES: int = max(1, _get_int("MAX_TOTAL_PAGES", 100))
    MAX_FILE_SIZE_MB: int = max(1, _get_int("MAX_FILE_SIZE_MB", 25))

    @property
    def max_file_size_bytes(self) -> int:
        return self.MAX_FILE_SIZE_MB * 1024 * 1024

    # Auth
    SESSION_TTL_HOURS: int = max(1, _get_int("SESSION_TTL_HOURS", 168))

    # Chunking
    CHUNK_SIZE_TOKENS: int = max(100, _get_int("CHUNK_SIZE_TOKENS", 500))
    CHUNK_OVERLAP_TOKENS: int = max(0, _get_int("CHUNK_OVERLAP_TOKENS", 80))

    # Retrieval
    TOP_K_RESULTS: int = max(1, _get_int("TOP_K_RESULTS", 3))
    MIN_RELEVANCE_SCORE: float = _get_float("MIN_RELEVANCE_SCORE", 0.25)

    # Scanned page detection heuristic
    SCANNED_PAGE_MIN_CHARS: int = _get_int("SCANNED_PAGE_MIN_CHARS", 30)

    # Embeddings
    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2").strip()

    # Ollama
    OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "llama3.2").strip()
    OLLAMA_TIMEOUT_SECONDS: int = max(10, _get_int("OLLAMA_TIMEOUT_SECONDS", 240))

    # Storage paths
    STORAGE_DIR: Path = Path(os.getenv("STORAGE_DIR", str(PROJECT_ROOT / "storage"))).resolve()

    @property
    def upload_dir(self) -> Path:
        return self.STORAGE_DIR / "uploads"

    @property
    def index_dir(self) -> Path:
        return self.STORAGE_DIR / "indexes"

    @property
    def database_path(self) -> Path:
        return self.STORAGE_DIR / "knowvia.db"

    @property
    def auth_secret_path(self) -> Path:
        return self.STORAGE_DIR / ".auth_secret"

    def user_faiss_index_path(self, user_id: str) -> Path:
        return self.index_dir / f"user_{user_id}.index"

    @property
    def auth_secret(self) -> str:
        env_secret = os.getenv("AUTH_SECRET", "").strip()
        if env_secret:
            return env_secret
        self.ensure_storage_dirs()
        if self.auth_secret_path.exists():
            saved = self.auth_secret_path.read_text(encoding="utf-8").strip()
            if saved:
                return saved
        generated = secrets.token_hex(32)
        self.auth_secret_path.write_text(generated, encoding="utf-8")
        return generated

    # CORS
    @property
    def cors_origins(self) -> list[str]:
        raw = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
        return [origin.strip() for origin in raw.split(",") if origin.strip()]

    def ensure_storage_dirs(self) -> None:
        self.STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.index_dir.mkdir(parents=True, exist_ok=True)


settings = Settings()
