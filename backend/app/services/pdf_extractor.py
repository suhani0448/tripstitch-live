from dataclasses import dataclass
import hashlib
import pymupdf

MAX_PDF_BYTES = 5 * 1024 * 1024  # 5 MB strict upload limit
MAX_PDF_PAGES = 10               # Prevent page-bomb DoS attacks
MAX_EXTRACTED_CHARS = 30_000     # Guard downstream regex/LLM memory
PDF_MAGIC_HEADER = b"%PDF-"


class TicketValidationError(ValueError):
    """Raised when an uploaded file fails security or format validation."""


@dataclass(frozen=True)
class ExtractedDocument:
    raw_text: str
    file_sha256: str
    page_count: int
    byte_size: int


def extract_pdf_in_memory(file_bytes: bytes) -> ExtractedDocument:
    """
    Validate and extract plain text from a PDF strictly in RAM ("Parse & Discard").
    Zero bytes are written to disk or object storage.
    """
    if not file_bytes:
        raise TicketValidationError("Uploaded file is empty.")

    byte_size = len(file_bytes)
    if byte_size > MAX_PDF_BYTES:
        raise TicketValidationError(
            f"File exceeds the maximum allowed size of {MAX_PDF_BYTES // (1024 * 1024)} MB."
        )

    # Verify actual file signature (magic bytes) rather than trusting the filename extension
    if not file_bytes.lstrip()[:5].startswith(PDF_MAGIC_HEADER):
        raise TicketValidationError(
            "Invalid file format. Only genuine PDF documents are accepted."
        )

    file_sha256 = hashlib.sha256(file_bytes).hexdigest()

    try:
        with pymupdf.open(stream=file_bytes, filetype="pdf") as doc:
            page_count = len(doc)
            if page_count == 0:
                raise TicketValidationError("PDF contains no readable pages.")
            if page_count > MAX_PDF_PAGES:
                raise TicketValidationError(
                    f"PDF has {page_count} pages; maximum supported is {MAX_PDF_PAGES}."
                )

            pages_text = [page.get_text("text") for page in doc]
    except TicketValidationError:
        raise
    except Exception as exc:
        raise TicketValidationError(f"Could not read PDF document: {exc}") from exc

    combined_text = "\n".join(pages_text).strip()
    if not combined_text:
        raise TicketValidationError(
            "No selectable text found in PDF. Please paste confirmation text or use manual entry."
        )

    if len(combined_text) > MAX_EXTRACTED_CHARS:
        combined_text = combined_text[:MAX_EXTRACTED_CHARS]

    return ExtractedDocument(
        raw_text=combined_text,
        file_sha256=file_sha256,
        page_count=page_count,
        byte_size=byte_size,
    )
