"""File-handling rules (BR-DOC-003 … BR-DOC-005). Pure Python (AR-02)."""

import re
from enum import StrEnum
from pathlib import PurePosixPath, PureWindowsPath

from insurance_shared.errors import BusinessRuleViolation, PayloadTooLargeError, UnsupportedMediaTypeError


class DocType(StrEnum):
    FIR = "FIR"
    DRIVING_LICENSE = "DRIVING_LICENSE"
    REGISTRATION_CERTIFICATE = "REGISTRATION_CERTIFICATE"
    REPAIR_ESTIMATE = "REPAIR_ESTIMATE"
    PHOTO = "PHOTO"
    MEDICAL_REPORT = "MEDICAL_REPORT"
    OTHER = "OTHER"


MAGIC_NUMBERS: list[tuple[bytes, str, str]] = [
    (b"%PDF-", "application/pdf", "pdf"),
    (b"\xff\xd8\xff", "image/jpeg", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "image/png", "png"),
]
_SAFE_CHARS = re.compile(r"[^A-Za-z0-9._-]")


def detect_content_type(data: bytes) -> tuple[str, str]:
    """Returns (content_type, extension) from magic bytes; raises for anything else (BR-DOC-003)."""
    for magic, content_type, extension in MAGIC_NUMBERS:
        if data.startswith(magic):
            return content_type, extension
    raise UnsupportedMediaTypeError("Only PDF, JPEG and PNG files are accepted", code="UNSUPPORTED_FILE_TYPE")


def ensure_size(size: int, max_bytes: int) -> None:
    # BR-DOC-004
    if size == 0:
        raise BusinessRuleViolation("Uploaded file is empty", code="EMPTY_FILE")
    if size > max_bytes:
        raise PayloadTooLargeError(f"File exceeds {max_bytes} bytes", code="FILE_TOO_LARGE")


def sanitize_filename(filename: str | None, extension: str) -> str:
    # BR-DOC-005: strip any directory component (both separators), then whitelist characters.
    base = PureWindowsPath(PurePosixPath(filename or "").name).name
    cleaned = _SAFE_CHARS.sub("_", base).lstrip(".")[:100]
    return cleaned or f"document.{extension}"
