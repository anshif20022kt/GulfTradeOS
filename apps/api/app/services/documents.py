import io
import shutil

from PIL import Image

from app.services.validation import extract_facts


class Extraction:
    def __init__(self, text: str, engine: str, notes: str = ""):
        self.text = text
        self.engine = engine
        self.notes = notes

    def as_dict(self) -> dict:
        return {
            "text": self.text,
            "engine": self.engine,
            "notes": self.notes,
            "facts": extract_facts(self.text),
        }


def extract_text(filename: str, data: bytes, content_type: str) -> Extraction:
    lowered = filename.lower()
    if content_type == "text/plain" or lowered.endswith(".txt"):
        return Extraction(data.decode("utf-8", errors="replace"), "text")
    if content_type == "application/pdf" or lowered.endswith(".pdf"):
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        pages = [(page.extract_text() or "") for page in reader.pages]
        text = "\n".join(pages).strip()
        notes = "" if text else "No embedded text was found in this PDF. A scanned PDF needs an image OCR step."
        return Extraction(text, "pypdf", notes)
    if content_type in {"image/png", "image/jpeg"} or lowered.endswith((".png", ".jpg", ".jpeg")):
        return _ocr_image(data)
    return Extraction("", "unsupported", "This file type is stored but not extracted.")


def _ocr_image(data: bytes) -> Extraction:
    if shutil.which("tesseract") is None:
        return Extraction("", "unavailable", "Tesseract OCR is not installed in this environment. The file was stored.")
    import pytesseract

    image = Image.open(io.BytesIO(data))
    text = pytesseract.image_to_string(image).strip()
    notes = "" if text else "Tesseract ran and did not find text."
    return Extraction(text, "tesseract", notes)
