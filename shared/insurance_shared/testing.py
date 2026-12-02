"""Test-support helpers shared by service test suites (never used by production code paths)."""

import uuid
import zlib

from insurance_shared.config import DEV_JWT_SECRET
from insurance_shared.security import Role, create_access_token


def make_token(
    role: Role = Role.CUSTOMER,
    subject: str | None = None,
    email: str = "user@example.com",
    secret: str = DEV_JWT_SECRET,
    issuer: str = "insurance-platform",
    expires_minutes: int = 60,
) -> str:
    token, _ = create_access_token(
        subject=subject or str(uuid.uuid4()), email=email, role=role, secret=secret,
        issuer=issuer, expires_minutes=expires_minutes,
    )
    return token


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _pdf_escape(text: str) -> bytes:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)").encode("latin-1")


def make_pdf(lines: list[str], *, compress: bool = False, min_size: int = 2048) -> bytes:
    """Builds a small, structurally valid PDF whose content stream shows the given text lines."""
    content = b"BT /F1 11 Tf 72 760 Td " + b" ".join(
        b"(" + _pdf_escape(line) + b") Tj 0 -14 Td" for line in lines
    ) + b" ET"
    if compress:
        content = zlib.compress(content)
    stream_dict = b"<< /Length %d%s >>" % (len(content), b" /Filter /FlateDecode" if compress else b"")
    body = (
        b"%PDF-1.4\n1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
        b"3 0 obj << /Type /Page /Parent 2 0 R /Contents 4 0 R >> endobj\n"
        b"4 0 obj " + stream_dict + b"\nstream\n" + content + b"\nendstream\nendobj\n"
    )
    padding = max(0, min_size - len(body) - 8)
    return body + b"%" + b"0" * padding + b"\n%%EOF"


def make_jpeg(size: int = 4096, seed: int = 0) -> bytes:
    """JPEG magic bytes followed by deterministic filler (distinct per seed)."""
    return b"\xff\xd8\xff\xe0" + bytes((i * 31 + seed) % 251 for i in range(size))


def make_png(size: int = 4096) -> bytes:
    return b"\x89PNG\r\n\x1a\n" + bytes(size)
