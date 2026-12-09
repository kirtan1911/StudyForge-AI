import os
import pymupdf
from fastapi import UploadFile
from app.core.config import Settings
from app.core.exceptions import AppError, ValidationAppError


async def extract_pdf_text(file: UploadFile, settings: Settings) -> dict:
    filename = os.path.basename(file.filename or "document.pdf")
    if not filename.lower().endswith(".pdf"):
        raise ValidationAppError("Only .pdf files are accepted.")

    content_type = (file.content_type or "").lower()
    if content_type and content_type not in {"application/pdf", "application/x-pdf", "application/octet-stream"}:
        raise ValidationAppError("Invalid MIME type for PDF upload.")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise ValidationAppError("Uploaded PDF file is empty.")
    if len(raw_bytes) > settings.max_upload_bytes:
        raise AppError(
            f"PDF exceeds maximum upload limit of {settings.MAX_UPLOAD_SIZE_MB} MB.",
            code="FILE_TOO_LARGE",
            status_code=413,
        )
    if not raw_bytes.startswith(b"%PDF-"):
        raise ValidationAppError("Invalid PDF file signature.")

    try:
        doc = pymupdf.open(stream=raw_bytes, filetype="pdf")
    except Exception as exc:
        raise ValidationAppError("Could not parse PDF document. It may be corrupted.") from exc

    try:
        if doc.is_encrypted:
            raise ValidationAppError("Encrypted or password-protected PDFs are not supported.")
        pages = []
        for idx, page in enumerate(doc):
            txt = (page.get_text("text") or "").strip()
            if txt:
                pages.append(f"[Page {idx + 1}]\n{txt}")
        full_text = "\n\n".join(pages).strip()
        page_count = len(doc)
    finally:
        doc.close()

    if len(full_text) < 40:
        raise ValidationAppError("PDF does not contain enough extractable text.")

    title = os.path.splitext(filename)[0].replace("_", " ").replace("-", " ").strip() or "Uploaded PDF"
    return {
        "title": title[:200],
        "filename": filename,
        "page_count": page_count,
        "raw_text": full_text[:250_000],
    }
