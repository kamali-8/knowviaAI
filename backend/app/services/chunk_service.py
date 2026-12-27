import math
import re
from typing import Any

from app.config import settings
from app.services.pdf_service import PageContent

# Approximate conversion for English prose: ~1.3 tokens per whitespace-delimited word.
TOKENS_PER_WORD = 1.3


def estimate_token_count(text: str) -> int:
    words = text.split()
    if not words:
        return 0
    return max(1, int(math.ceil(len(words) * TOKENS_PER_WORD)))


def _split_page_into_word_chunks(
    text: str,
    target_tokens: int,
    overlap_tokens: int,
) -> list[str]:
    """
    Split a single page's text into overlapping chunks targeting ~target_tokens
    with ~overlap_tokens overlap while preferring sentence/paragraph boundaries.
    """
    words = re.findall(r"\S+", text)
    if not words:
        return []

    target_words = max(40, int(round(target_tokens / TOKENS_PER_WORD)))
    overlap_words = max(0, int(round(overlap_tokens / TOKENS_PER_WORD)))
    if overlap_words >= target_words:
        overlap_words = max(0, target_words // 4)

    if len(words) <= target_words:
        return [" ".join(words)]

    chunks: list[str] = []
    start = 0
    total_words = len(words)

    while start < total_words:
        raw_end = min(total_words, start + target_words)
        end = raw_end

        # Prefer ending on a sentence boundary within the last 20% of the chunk window
        if raw_end < total_words:
            min_boundary = start + int(target_words * 0.8)
            for idx in range(raw_end - 1, min_boundary - 1, -1):
                if words[idx].endswith((".", "!", "?", ";", ":")):
                    end = idx + 1
                    break

        chunk_text = " ".join(words[start:end]).strip()
        if chunk_text:
            chunks.append(chunk_text)

        if end >= total_words:
            break

        next_start = end - overlap_words
        if next_start <= start:
            next_start = end
        start = next_start

    return chunks


def chunk_document_pages(
    document_id: str,
    filename: str,
    pages: list[PageContent],
    chunk_size_tokens: int | None = None,
    chunk_overlap_tokens: int | None = None,
) -> list[dict[str, Any]]:
    """
    Create traceable chunks per PDF page so every chunk maps cleanly
    to its exact original document ID, filename, and page number.
    """
    target_tokens = chunk_size_tokens or settings.CHUNK_SIZE_TOKENS
    overlap_tokens = (
        settings.CHUNK_OVERLAP_TOKENS
        if chunk_overlap_tokens is None
        else chunk_overlap_tokens
    )

    all_chunks: list[dict[str, Any]] = []
    chunk_index = 0

    for page in pages:
        if not page.text or page.is_empty:
            continue
        # Skip scanned stub pages with virtually no selectable characters
        if page.is_likely_scanned and len(page.text.strip()) < settings.SCANNED_PAGE_MIN_CHARS:
            continue

        page_chunks = _split_page_into_word_chunks(
            text=page.text,
            target_tokens=target_tokens,
            overlap_tokens=overlap_tokens,
        )
        for text in page_chunks:
            all_chunks.append(
                {
                    "document_id": document_id,
                    "filename": filename,
                    "page_number": page.page_number,
                    "chunk_index": chunk_index,
                    "chunk_text": text,
                    "token_count": estimate_token_count(text),
                }
            )
            chunk_index += 1

    return all_chunks
