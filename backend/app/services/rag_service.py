from typing import Any

from app.config import settings
from app.database import db
from app.services.embedding_service import embedding_service
from app.services.ollama_service import ollama_service
from app.services.vector_service import vector_service

INSUFFICIENT_INFO_MESSAGE = (
    "I could not find sufficient information in your uploaded documents to answer this question."
)

# Keep total LLM prompt compact so local CPU models respond quickly within num_ctx=2048
MAX_CHUNK_CONTEXT_CHARS = 1200
MAX_TOTAL_CONTEXT_CHARS = 4200

_REFUSAL_PHRASES = (
    "do not provide enough information",
    "do not contain sufficient information",
    "does not contain sufficient information",
    "does not provide enough information",
    "could not find sufficient information",
    "cannot find sufficient information",
    "not enough information in the provided",
    "not enough information in the uploaded",
    "not mentioned in the provided",
    "not mentioned in the supplied",
    "insufficient information in the provided",
    "insufficient information in the uploaded",
)


class NoDocumentsAvailableError(Exception):
    """Raised when the user asks a question before any document is processed."""


class EmptyQuestionError(Exception):
    """Raised when the user submits a blank question."""


def _make_snippet(text: str, max_chars: int = 320) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= max_chars:
        return cleaned
    truncated = cleaned[:max_chars].rsplit(" ", 1)[0]
    return f"{truncated}..."


def _looks_like_insufficient_answer(answer: str) -> bool:
    lowered = answer.lower()
    return any(phrase in lowered for phrase in _REFUSAL_PHRASES)


def ask_question(question: str, user_id: str) -> dict[str, Any]:
    cleaned_question = question.strip()
    if not cleaned_question:
        raise EmptyQuestionError("Please enter a question before submitting.")

    total_chunks = db.count_chunks(user_id=user_id)
    if total_chunks == 0 or vector_service.total_vectors(user_id) == 0:
        raise NoDocumentsAvailableError(
            "No processed documents are available in your profile yet. Please upload and process a PDF first."
        )

    # 1. Embed the user's question locally
    query_vector = embedding_service.embed_query(cleaned_question)

    # 2. Retrieve top-K most relevant chunks strictly from this user's FAISS index
    hits = vector_service.search(user_id, query_vector, settings.TOP_K_RESULTS)
    if not hits:
        return {
            "answer": INSUFFICIENT_INFO_MESSAGE,
            "sufficient_information": False,
            "citations": [],
            "model": settings.OLLAMA_MODEL,
            "retrieved_chunks": 0,
        }

    # 3. Map FAISS IDs back to this user's SQLite chunk rows + document filenames
    faiss_ids = [faiss_id for faiss_id, _ in hits]
    chunk_map = db.get_chunks_by_faiss_ids(faiss_ids, user_id=user_id)

    retrieved_items: list[dict[str, Any]] = []
    for faiss_id, score in hits:
        row = chunk_map.get(faiss_id)
        if not row:
            continue
        retrieved_items.append({"chunk": row, "score": score})

    if not retrieved_items:
        return {
            "answer": INSUFFICIENT_INFO_MESSAGE,
            "sufficient_information": False,
            "citations": [],
            "model": settings.OLLAMA_MODEL,
            "retrieved_chunks": 0,
        }

    # 4. Enforce honest relevance threshold before sending to the LLM
    best_score = retrieved_items[0]["score"]
    if best_score < settings.MIN_RELEVANCE_SCORE:
        return {
            "answer": INSUFFICIENT_INFO_MESSAGE,
            "sufficient_information": False,
            "citations": [],
            "model": settings.OLLAMA_MODEL,
            "retrieved_chunks": len(retrieved_items),
        }

    relevant_items = [
        item for item in retrieved_items if item["score"] >= settings.MIN_RELEVANCE_SCORE
    ] or [retrieved_items[0]]

    # 5. Build grounded, token-budgeted context blocks for Ollama
    context_blocks: list[str] = []
    citations: list[dict[str, Any]] = []
    used_chars = 0
    for idx, item in enumerate(relevant_items, start=1):
        row = item["chunk"]
        score = item["score"]
        raw_text = " ".join(str(row["chunk_text"]).split())
        remaining = MAX_TOTAL_CONTEXT_CHARS - used_chars
        if remaining <= 200 and context_blocks:
            break
        limit = min(MAX_CHUNK_CONTEXT_CHARS, max(200, remaining))
        if len(raw_text) > limit:
            context_text = raw_text[:limit].rsplit(" ", 1)[0] + "..."
        else:
            context_text = raw_text
        used_chars += len(context_text)

        context_blocks.append(
            f"[Source {idx} | {row['filename']} | p.{row['page_number']}]\n"
            f"{context_text}"
        )
        citations.append(
            {
                "document_id": row["document_id"],
                "filename": row["filename"],
                "page_number": int(row["page_number"]),
                "snippet": _make_snippet(row["chunk_text"]),
                "score": round(float(score), 4),
            }
        )

    # 6. Generate answer via local Ollama LLM
    answer = ollama_service.generate_answer(cleaned_question, context_blocks)

    if _looks_like_insufficient_answer(answer):
        return {
            "answer": INSUFFICIENT_INFO_MESSAGE,
            "sufficient_information": False,
            "citations": [],
            "model": settings.OLLAMA_MODEL,
            "retrieved_chunks": len(relevant_items),
        }

    return {
        "answer": answer,
        "sufficient_information": True,
        "citations": citations,
        "model": settings.OLLAMA_MODEL,
        "retrieved_chunks": len(relevant_items),
    }
