from pathlib import Path
from typing import Optional
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status

from app.core.config import get_settings
from app.core.exceptions import AppException


def detect_image_extension(content: bytes) -> Optional[str]:
    """Validate actual image file signature via magic bytes."""
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if content.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "webp"
    return None


def detect_document_extension(content: bytes) -> Optional[str]:
    """Validate image or PDF file signature via magic bytes."""
    img_ext = detect_image_extension(content)
    if img_ext:
        return img_ext
    if content.startswith(b"%PDF-"):
        return "pdf"
    return None


async def save_validated_image(file: UploadFile, subdir: str) -> str:
    return await _save_validated_upload(file, subdir, allow_pdf=False)


async def save_validated_document(file: UploadFile, subdir: str) -> str:
    return await _save_validated_upload(file, subdir, allow_pdf=True)


async def _save_validated_upload(file: UploadFile, subdir: str, *, allow_pdf: bool) -> str:
    """Validate uploaded file size & magic bytes and return generated safe filename."""
    settings = get_settings()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    raw_bytes = await file.read(max_bytes + 1)
    if len(raw_bytes) > max_bytes:
        raise AppException(
            f"File exceeds maximum size of {settings.MAX_UPLOAD_SIZE_MB} MB",
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            code="FILE_TOO_LARGE",
        )

    ext = detect_document_extension(raw_bytes) if allow_pdf else detect_image_extension(raw_bytes)
    if not ext:
        allowed = "PNG, JPEG, WebP, or PDF" if allow_pdf else "PNG, JPEG, or WebP"
        raise AppException(
            f"Unsupported file format. Only valid {allowed} files are permitted.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_FILE_FORMAT",
        )

    target_dir = Path(settings.UPLOAD_DIR) / subdir
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid4().hex}.{ext}"
    (target_dir / filename).write_bytes(raw_bytes)
    return filename


def resolve_safe_upload(subdir: str, filename: str) -> Path:
    """Resolve an uploaded file strictly inside UPLOAD_DIR/subdir preventing path traversal."""
    settings = get_settings()
    safe_name = Path(filename).name
    base_dir = (Path(settings.UPLOAD_DIR) / subdir).resolve()
    target = (base_dir / safe_name).resolve()
    if not str(target).startswith(str(base_dir)) or not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")
    return target
