import io

from pypdf import PdfReader

MAX_RESUME_PDF_BYTES = 5 * 1024 * 1024
PDF_MAGIC = b"%PDF"


class ResumePdfError(ValueError):
    """Raised when uploaded resume bytes cannot be accepted or parsed."""


def extract_resume_pdf_bytes(content: bytes, filename: str | None = None) -> str:
    """Extract plain text from an uploaded PDF resume.

    Enforces the 5 MB size limit and ``%PDF`` magic header before parsing,
    then concatenates the text of every page that yields any. Guards the
    upload boundary, so all user-facing failures are reported as
    :class:`ResumePdfError` rather than pypdf internals.

    Args:
        content: Raw bytes of the uploaded file.
        filename: Optional display name used in error messages.

    Returns:
        Non-empty extracted text with pages separated by blank lines.

    Raises:
        ResumePdfError: If the payload is not bytes, exceeds the size limit,
            lacks the PDF header, cannot be parsed, or yields no text
            (for example a scanned image).
    """
    label = filename or "uploaded resume"
    if not isinstance(content, (bytes, bytearray)):
        raise ResumePdfError(f"{label} must be bytes.")
    if len(content) > MAX_RESUME_PDF_BYTES:
        raise ResumePdfError(
            f"{label} exceeds the {MAX_RESUME_PDF_BYTES // (1024 * 1024)} MB limit."
        )
    if not content.startswith(PDF_MAGIC):
        raise ResumePdfError(f"{label} is not a PDF (missing %PDF header).")
    try:
        reader = PdfReader(io.BytesIO(content))
        text = "\n\n".join(
            page_text for page in reader.pages if (page_text := page.extract_text())
        ).strip()
    except Exception as e:
        raise ResumePdfError(f"{label} could not be parsed as PDF: {e}") from e
    if not text:
        raise ResumePdfError(
            f"{label} contains no extractable text (likely a scanned image); upload a text-based PDF or paste the resume text."
        )
    return text
