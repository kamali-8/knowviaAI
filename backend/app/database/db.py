import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Generator, Optional

from app.config import settings


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def get_connection() -> Generator[sqlite3.Connection, None, None]:
    settings.ensure_storage_dirs()
    conn = sqlite3.connect(str(settings.database_path), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Initialize SQLite schema with users, sessions, documents, and chunks tables."""
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                name_lower TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                password_fingerprint TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_users_name_lower ON users (name_lower);

            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions (user_id);

            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                user_id TEXT,
                filename TEXT NOT NULL,
                file_path TEXT NOT NULL,
                file_size_bytes INTEGER NOT NULL DEFAULT 0,
                page_count INTEGER NOT NULL DEFAULT 0,
                chunk_count INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'uploaded',
                status_message TEXT,
                empty_pages INTEGER NOT NULL DEFAULT 0,
                scanned_pages INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id TEXT NOT NULL,
                chunk_text TEXT NOT NULL,
                page_number INTEGER NOT NULL,
                chunk_index INTEGER NOT NULL,
                token_count INTEGER NOT NULL DEFAULT 0,
                faiss_id INTEGER UNIQUE,
                FOREIGN KEY (document_id) REFERENCES documents (id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_chunks_document_id ON chunks (document_id);
            CREATE INDEX IF NOT EXISTS idx_chunks_faiss_id ON chunks (faiss_id);
            """
        )

        # Safe migration for pre-auth SQLite databases missing documents.user_id
        columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(documents);").fetchall()
        }
        if "user_id" not in columns:
            conn.execute("ALTER TABLE documents ADD COLUMN user_id TEXT;")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_documents_user_id ON documents (user_id);"
        )


def check_db_health() -> tuple[bool, Optional[str]]:
    try:
        with get_connection() as conn:
            conn.execute("SELECT 1;").fetchone()
        return True, None
    except Exception as exc:
        return False, str(exc)


# ------------------------------------------------------------
# Users & Sessions
# ------------------------------------------------------------

def user_name_exists(name_lower: str) -> bool:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM users WHERE name_lower = ? LIMIT 1",
            (name_lower,),
        ).fetchone()
    return row is not None


def password_fingerprint_exists(fingerprint: str) -> bool:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM users WHERE password_fingerprint = ? LIMIT 1",
            (fingerprint,),
        ).fetchone()
    return row is not None


def create_user(
    user_id: str,
    name: str,
    name_lower: str,
    password_hash: str,
    password_fingerprint: str,
) -> dict[str, Any]:
    created_at = utc_now_iso()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO users (id, name, name_lower, password_hash, password_fingerprint, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (user_id, name, name_lower, password_hash, password_fingerprint, created_at),
        )
    return {
        "id": user_id,
        "name": name,
        "created_at": created_at,
    }


def get_users_by_name_lower(name_lower: str) -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM users WHERE name_lower = ?",
            (name_lower,),
        ).fetchall()
    return [dict(row) for row in rows]


def create_session(token: str, user_id: str, expires_at: str) -> None:
    created_at = utc_now_iso()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO sessions (token, user_id, created_at, expires_at)
            VALUES (?, ?, ?, ?)
            """,
            (token, user_id, created_at, expires_at),
        )


def get_session_user(token: str) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT u.id, u.name, u.created_at, s.expires_at
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()
    if not row:
        return None
    return dict(row)


def delete_session(token: str) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))


def count_users() -> int:
    with get_connection() as conn:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
    return int(row["cnt"] or 0)


# ------------------------------------------------------------
# Documents (strictly scoped by user_id)
# ------------------------------------------------------------

def create_document(
    document_id: str,
    user_id: str,
    filename: str,
    file_path: str,
    file_size_bytes: int,
    page_count: int,
    status: str = "uploaded",
    status_message: Optional[str] = None,
) -> dict[str, Any]:
    created_at = utc_now_iso()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO documents (
                id, user_id, filename, file_path, file_size_bytes, page_count,
                chunk_count, status, status_message, empty_pages, scanned_pages, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, 0, 0, ?)
            """,
            (
                document_id,
                user_id,
                filename,
                file_path,
                file_size_bytes,
                page_count,
                status,
                status_message,
                created_at,
            ),
        )
    doc = get_document(document_id, user_id)
    assert doc is not None
    return doc


def get_document(document_id: str, user_id: str) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM documents WHERE id = ? AND user_id = ?",
            (document_id, user_id),
        ).fetchone()
    return dict(row) if row else None


def list_documents(user_id: str) -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM documents WHERE user_id = ? ORDER BY created_at DESC",
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def update_document_status(
    document_id: str,
    user_id: str,
    status: str,
    status_message: Optional[str] = None,
    chunk_count: Optional[int] = None,
    empty_pages: Optional[int] = None,
    scanned_pages: Optional[int] = None,
) -> Optional[dict[str, Any]]:
    fields = ["status = ?", "status_message = ?"]
    params: list[Any] = [status, status_message]

    if chunk_count is not None:
        fields.append("chunk_count = ?")
        params.append(chunk_count)
    if empty_pages is not None:
        fields.append("empty_pages = ?")
        params.append(empty_pages)
    if scanned_pages is not None:
        fields.append("scanned_pages = ?")
        params.append(scanned_pages)

    params.extend([document_id, user_id])
    with get_connection() as conn:
        conn.execute(
            f"UPDATE documents SET {', '.join(fields)} WHERE id = ? AND user_id = ?",
            tuple(params),
        )
    return get_document(document_id, user_id)


def get_workspace_stats(user_id: str) -> dict[str, Any]:
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_documents,
                SUM(CASE WHEN status IN ('processed', 'processed_with_warnings') THEN 1 ELSE 0 END) AS processed_documents,
                COALESCE(SUM(CASE WHEN status != 'failed' THEN page_count ELSE 0 END), 0) AS total_pages,
                COALESCE(SUM(CASE WHEN status IN ('processed', 'processed_with_warnings') THEN page_count ELSE 0 END), 0) AS processed_pages,
                COALESCE(SUM(chunk_count), 0) AS total_chunks,
                COALESCE(SUM(file_size_bytes), 0) AS storage_bytes
            FROM documents
            WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()

    total_pages = int(row["total_pages"] or 0)
    max_pages = settings.MAX_TOTAL_PAGES
    return {
        "total_documents": int(row["total_documents"] or 0),
        "processed_documents": int(row["processed_documents"] or 0),
        "total_pages": total_pages,
        "processed_pages": int(row["processed_pages"] or 0),
        "max_total_pages": max_pages,
        "remaining_pages": max(0, max_pages - total_pages),
        "total_chunks": int(row["total_chunks"] or 0),
        "storage_bytes": int(row["storage_bytes"] or 0),
    }


def get_global_stats() -> dict[str, Any]:
    """Aggregate stats for public /health without exposing user documents."""
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_documents,
                SUM(CASE WHEN status IN ('processed', 'processed_with_warnings') THEN 1 ELSE 0 END) AS processed_documents,
                COALESCE(SUM(CASE WHEN status != 'failed' THEN page_count ELSE 0 END), 0) AS total_pages,
                COALESCE(SUM(CASE WHEN status IN ('processed', 'processed_with_warnings') THEN page_count ELSE 0 END), 0) AS processed_pages,
                COALESCE(SUM(chunk_count), 0) AS total_chunks,
                COALESCE(SUM(file_size_bytes), 0) AS storage_bytes
            FROM documents
            """
        ).fetchone()

    max_pages = settings.MAX_TOTAL_PAGES
    total_pages = int(row["total_pages"] or 0)
    return {
        "total_documents": int(row["total_documents"] or 0),
        "processed_documents": int(row["processed_documents"] or 0),
        "total_pages": total_pages,
        "processed_pages": int(row["processed_pages"] or 0),
        "max_total_pages": max_pages,
        "remaining_pages": max(0, max_pages - total_pages),
        "total_chunks": int(row["total_chunks"] or 0),
        "storage_bytes": int(row["storage_bytes"] or 0),
    }


# ------------------------------------------------------------
# Chunks (strictly scoped by user_id)
# ------------------------------------------------------------

def get_document_faiss_ids(document_id: str, user_id: str) -> list[int]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT c.faiss_id
            FROM chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE c.document_id = ? AND d.user_id = ? AND c.faiss_id IS NOT NULL
            """,
            (document_id, user_id),
        ).fetchall()
    return [int(row["faiss_id"]) for row in rows]


def delete_chunks_for_document(document_id: str, user_id: str) -> list[int]:
    """Delete chunks for a user-owned document and return removed FAISS IDs."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT c.faiss_id
            FROM chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE c.document_id = ? AND d.user_id = ? AND c.faiss_id IS NOT NULL
            """,
            (document_id, user_id),
        ).fetchall()
        faiss_ids = [int(row["faiss_id"]) for row in rows]
        conn.execute(
            """
            DELETE FROM chunks
            WHERE document_id = ?
              AND document_id IN (SELECT id FROM documents WHERE id = ? AND user_id = ?)
            """,
            (document_id, document_id, user_id),
        )
    return faiss_ids


def insert_chunks_with_faiss_ids(
    document_id: str,
    chunks: list[dict[str, Any]],
) -> list[int]:
    """Insert chunk records and assign each chunk's SQLite ID as its FAISS vector ID."""
    faiss_ids: list[int] = []
    with get_connection() as conn:
        for chunk in chunks:
            cursor = conn.execute(
                """
                INSERT INTO chunks (
                    document_id, chunk_text, page_number, chunk_index, token_count
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    document_id,
                    chunk["chunk_text"],
                    chunk["page_number"],
                    chunk["chunk_index"],
                    chunk["token_count"],
                ),
            )
            row_id = int(cursor.lastrowid)
            conn.execute(
                "UPDATE chunks SET faiss_id = ? WHERE id = ?",
                (row_id, row_id),
            )
            faiss_ids.append(row_id)
    return faiss_ids


def get_chunks_by_faiss_ids(faiss_ids: list[int], user_id: str) -> dict[int, dict[str, Any]]:
    if not faiss_ids:
        return {}
    placeholders = ",".join("?" for _ in faiss_ids)
    with get_connection() as conn:
        rows = conn.execute(
            f"""
            SELECT
                c.id,
                c.document_id,
                c.chunk_text,
                c.page_number,
                c.chunk_index,
                c.token_count,
                c.faiss_id,
                d.filename
            FROM chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE c.faiss_id IN ({placeholders})
              AND d.user_id = ?
            """,
            tuple(faiss_ids) + (user_id,),
        ).fetchall()
    return {int(row["faiss_id"]): dict(row) for row in rows}


def count_chunks(user_id: Optional[str] = None) -> int:
    with get_connection() as conn:
        if user_id is None:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM chunks").fetchone()
        else:
            row = conn.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM chunks c
                JOIN documents d ON d.id = c.document_id
                WHERE d.user_id = ?
                """,
                (user_id,),
            ).fetchone()
    return int(row["cnt"] or 0)


def delete_document(document_id: str, user_id: str) -> list[int]:
    """Delete a user-owned document (cascading its chunks) and return removed FAISS IDs."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT c.faiss_id
            FROM chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE c.document_id = ? AND d.user_id = ? AND c.faiss_id IS NOT NULL
            """,
            (document_id, user_id),
        ).fetchall()
        faiss_ids = [int(row["faiss_id"]) for row in rows]
        conn.execute(
            "DELETE FROM documents WHERE id = ? AND user_id = ?",
            (document_id, user_id),
        )
    return faiss_ids
