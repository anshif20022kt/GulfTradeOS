import re
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile

from app.config import get_settings
from app.services.documents import extract_text

ALLOWED_TYPES = {
    "application/pdf": ".pdf",
    "text/plain": ".txt",
    "image/png": ".png",
    "image/jpeg": ".jpg",
}
LINK_KEY_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _./-]{0,79}")


def clean_link_key(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    if not LINK_KEY_RE.fullmatch(value):
        raise HTTPException(status_code=422, detail="Link key may contain letters, numbers, spaces, and the characters - _ . /")
    return value


def save_upload(company_id: int, upload: UploadFile) -> tuple[Path, str, bytes]:
    settings = get_settings()
    content_type = (upload.content_type or "").split(";")[0].strip().lower()
    suffix = ALLOWED_TYPES.get(content_type)
    if suffix is None:
        raise HTTPException(status_code=415, detail="Upload a PDF, text file, PNG, or JPEG")
    data = upload.file.read()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(data) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.max_upload_mb} MB")
    if not data:
        raise HTTPException(status_code=422, detail="The file is empty")
    directory = Path(settings.upload_dir) / str(company_id)
    directory.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{suffix}"
    path = directory / stored_name
    path.write_bytes(data)
    return path, content_type, data


def extraction_for(filename: str, data: bytes, content_type: str):
    return extract_text(filename, data, content_type)
