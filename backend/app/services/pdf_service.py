from dataclasses import dataclass
from pathlib import Path
import re
import pymupdf as fitz  # PyMuPDF

from app.config import settings


class PDFProcessingError(Exception):
    """Raised when a PDF cannot be validated or extracted."""


@dataclass
class PageContent:
    page_number: int
    text: str
    is_empty: bool
    is_likely_scanned: bool


@dataclass
class ExtractedDocument:
    total_pages: int
    pages: list[PageContent]
    empty_pages: int
    scanned_pages: int
    extractable_pages: int


def _normalize_page_text(text: str) -> str:
    """Clean extraction whitespace while preserving paragraph structure."""
    if not text:
        return ""
    # Replace CRLF/CR with LF and collapse non-breaking spaces
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    # Collapse repeated spaces/tabs inside lines
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in normalized.split("\n")]
    cleaned = "\n".join(lines)
    # Collapse 3+ consecutive newlines down to paragraph break
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def validate_pdf_and_count_pages(file_path: Path) -> int:
    """Open a PDF file with PyMuPDF, verify it is readable, and return page count."""
    if not file_path.exists():
        raise PDFProcessingError("Uploaded PDF file could not be found on disk.")

    doc = None
    try:
        doc = fitz.open(str(file_path))
        if doc.is_encrypted:
            raise PDFProcessingError(
                "This PDF is password-protected or encrypted. Please upload an unlocked PDF."
            )
        page_count = int(doc.page_count)
        if page_count <= 0:
            raise PDFProcessingError("This PDF contains zero pages.")
        return page_count
    except PDFProcessingError:
        raise
    except (fitz.FileDataError, RuntimeError, ValueError) as exc:
        raise PDFProcessingError(
            f"The uploaded file is corrupted or not a valid PDF document ({exc})."
        ) from exc
    except Exception as exc:
        raise PDFProcessingError(f"Failed to read PDF file: {exc}") from exc
    finally:
        if doc is not None:
            doc.close()


def extract_pages(file_path: Path) -> ExtractedDocument:
    """Extract text page by page while preserving original 1-based PDF page numbers."""
    if not file_path.exists():
        raise PDFProcessingError("PDF file is missing from local storage.")

    doc = None
    try:
        doc = fitz.open(str(file_path))
        if doc.is_encrypted:
            raise PDFProcessingError(
                "This PDF is password-protected or encrypted. Please upload an unlocked PDF."
            )
        total_pages = int(doc.page_count)
        if total_pages <= 0:
            raise PDFProcessingError("This PDF contains zero pages.")

        pages: list[PageContent] = []
        empty_pages = 0
        scanned_pages = 0
        extractable_pages = 0

        for idx in range(total_pages):
            page_number = idx + 1
            page = doc.load_page(idx)
            raw_text = page.get_text("text")
            cleaned_text = _normalize_page_text(raw_text)
            char_count = len(cleaned_text)

            has_images = False
            if char_count < settings.SCANNED_PAGE_MIN_CHARS:
                try:
                    has_images = len(page.get_images(full=True)) > 0
                except Exception:
                    has_images = False

            is_empty = char_count == 0 and not has_images
            is_likely_scanned = char_count < settings.SCANNED_PAGE_MIN_CHARS and has_images

            if is_empty:
                empty_pages += 1
            elif is_likely_scanned:
                scanned_pages += 1

            if char_count > 0:
                extractable_pages += 1

            pages.append(
                PageContent(
                    page_number=page_number,
                    text=cleaned_text,
                    is_empty=is_empty,
                    is_likely_scanned=is_likely_scanned,
                )
            )

        if extractable_pages == 0:
            if scanned_pages > 0:
                raise PDFProcessingError(
                    "This PDF appears to consist of scanned images with no selectable text. "
                    "OCR is not supported in KNOWVIA AI Version 1. Please upload a text-based PDF."
                )
            raise PDFProcessingError(
                "No extractable text was found in this PDF. It appears to be empty."
            )

        return ExtractedDocument(
            total_pages=total_pages,
            pages=pages,
            empty_pages=empty_pages,
            scanned_pages=scanned_pages,
            extractable_pages=extractable_pages,
        )
    except PDFProcessingError:
        raise
    except (fitz.FileDataError, RuntimeError, ValueError) as exc:
        raise PDFProcessingError(
            f"Text extraction failed because the PDF is corrupted or unreadable ({exc})."
        ) from exc
    except Exception as exc:
        raise PDFProcessingError(f"Unexpected error during PDF text extraction: {exc}") from exc
    finally:
        if doc is not None:
            doc.close()
