"""Upload validation, text extraction (PDF, DOCX, image OCR) and app-managed storage."""
from __future__ import annotations

import io
import shutil
import zipfile
from dataclasses import dataclass
from pathlib import Path

from ...core.config import get_settings
from ...core.security import new_token, safe_filename, storage_path
from .extract import clean_text

MAX_PDF_PAGES = 20
ALLOWED = {
    "pdf": ("application/pdf", b"%PDF-"),
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", b"PK"),
    "png": ("image/png", b"\x89PNG\r\n\x1a\n"),
    "jpg": ("image/jpeg", b"\xff\xd8\xff"),
    "jpeg": ("image/jpeg", b"\xff\xd8\xff"),
}


class DocumentError(Exception):
    """`.user_message` is safe to show the user."""

    def __init__(self, user_message: str, code: str = "bad_document"):
        super().__init__(user_message)
        self.user_message = user_message
        self.code = code


@dataclass
class ExtractedDocument:
    text: str
    kind: str  # pdf/docx/image
    pages: int = 0
    method: str = "text"
    warnings: list[str] | None = None


def validate_upload(filename: str, data: bytes, allow_images: bool = True) -> str:
    """Return the validated extension. Checks size, extension and magic bytes (not just the filename)."""
    s = get_settings()
    if not data:
        raise DocumentError("That file is empty.", "empty")
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise DocumentError(f"That file is larger than {s.max_upload_mb} MB.", "too_large")
    ext = Path(filename or "").suffix.lower().lstrip(".")
    if ext not in ALLOWED or (not allow_images and ext in {"png", "jpg", "jpeg"}):
        types = "PDF or DOCX" if not allow_images else "PDF, DOCX, PNG or JPG"
        raise DocumentError(f"Upload a {types} file.", "bad_type")
    magic = ALLOWED[ext][1]
    if not data.startswith(magic):
        raise DocumentError("The file contents do not match its extension.", "bad_magic")
    if ext == "docx":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if "word/document.xml" not in z.namelist():
                    raise DocumentError("That is not a valid Word (.docx) document.", "bad_docx")
                total = sum(i.file_size for i in z.infolist())
                if total > 80 * 1024 * 1024:
                    raise DocumentError("That document expands to an unsafe size.", "zip_bomb")
        except zipfile.BadZipFile:
            raise DocumentError("That is not a valid Word (.docx) document.", "bad_docx")
    return "jpg" if ext == "jpeg" else ext


def mime_for(ext: str) -> str:
    return ALLOWED[ext][0]


def store_upload(data: bytes, ext: str) -> str:
    """Write to the upload dir under a generated name; return the relative path."""
    s = get_settings()
    rel = f"{new_token()[:24]}.{ext}"
    p = storage_path(s.upload_dir, rel)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return rel


def read_stored(relative: str) -> bytes:
    return storage_path(get_settings().upload_dir, relative).read_bytes()


def pdf_text(data: bytes) -> ExtractedDocument:
    import fitz  # PyMuPDF

    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception:
        raise DocumentError("That PDF could not be opened. It may be damaged or password-protected.", "bad_pdf")
    try:
        if doc.needs_pass:
            raise DocumentError("That PDF is password-protected. Remove the password and upload it again.", "pdf_encrypted")
        pages = min(len(doc), MAX_PDF_PAGES)
        parts = [doc[i].get_text("text") for i in range(pages)]
        warnings = []
        if len(doc) > MAX_PDF_PAGES:
            warnings.append(f"Only the first {MAX_PDF_PAGES} pages were read.")
    finally:
        doc.close()
    text = clean_text("\n".join(parts))
    if len(text) < 40:
        raise DocumentError(
            "This PDF has no selectable text (it looks like a scan or image). Upload a text-based PDF, a screenshot image (if OCR is set up), or paste the text.",
            "pdf_no_text",
        )
    return ExtractedDocument(text=text, kind="pdf", pages=pages, warnings=warnings)


def docx_text(data: bytes) -> ExtractedDocument:
    import docx

    try:
        d = docx.Document(io.BytesIO(data))
    except Exception:
        raise DocumentError("That Word document could not be read.", "bad_docx")
    lines = [p.text for p in d.paragraphs]
    for table in d.tables:
        for row in table.rows:
            cells = []
            for c in row.cells:
                if c.text.strip() and c.text.strip() not in cells:
                    cells.append(c.text.strip())
            if cells:
                lines.append(" | ".join(cells))
    text = clean_text("\n".join(lines))
    if len(text) < 20:
        raise DocumentError("That Word document has no readable text.", "docx_no_text")
    return ExtractedDocument(text=text, kind="docx")


def ocr_available() -> tuple[bool, str]:
    try:
        import pytesseract

        if not shutil.which("tesseract"):
            # pytesseract may be configured with an explicit path
            pytesseract.get_tesseract_version()
        else:
            pytesseract.get_tesseract_version()
        return True, "OCR is available."
    except Exception:
        return False, "OCR is not set up on this computer. Install Tesseract (https://github.com/tesseract-ocr/tesseract) or paste the text instead."


def image_text(data: bytes) -> ExtractedDocument:
    ok, msg = ocr_available()
    if not ok:
        raise DocumentError(msg, "ocr_unavailable")
    import pytesseract
    from PIL import Image

    try:
        img = Image.open(io.BytesIO(data))
        img.load()
        if img.width * img.height > 40_000_000:
            raise DocumentError("That image is too large to read.", "image_too_large")
        text = clean_text(pytesseract.image_to_string(img.convert("L")))
    except DocumentError:
        raise
    except Exception:
        raise DocumentError("That image could not be read.", "bad_image")
    if len(text) < 20:
        raise DocumentError("No readable text was found in that image. Try a sharper screenshot or paste the text.", "ocr_empty")
    return ExtractedDocument(text=text, kind="image", method="ocr", warnings=["Text came from OCR and may contain mistakes. Check it before verifying."])


def extract_document(ext: str, data: bytes) -> ExtractedDocument:
    if ext == "pdf":
        return pdf_text(data)
    if ext == "docx":
        return docx_text(data)
    return image_text(data)
