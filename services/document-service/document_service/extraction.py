"""Best-effort text extraction. PDFs: text-show operators in plain or Flate-compressed content streams.
Images return None (OCR is roadmap item R2), which the validation agent treats as NEEDS_REVIEW."""

import re
import zlib

_STREAM = re.compile(rb"stream\r?\n(.*?)\r?\nendstream", re.DOTALL)
_TJ = re.compile(rb"\(((?:\\.|[^\\)])*)\)\s*Tj")
_TJ_ARRAY = re.compile(rb"\[((?:[^\]\\]|\\.)*)\]\s*TJ")
_STRING = re.compile(rb"\(((?:\\.|[^\\)])*)\)")
_ESCAPES = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"(": b"(", b")": b")", b"\\": b"\\"}
MAX_TEXT_CHARS = 20_000


def _unescape(raw: bytes) -> str:
    out = re.sub(rb"\\(.)", lambda m: _ESCAPES.get(m.group(1), m.group(1)), raw)
    return out.decode("latin-1")


def _content_streams(data: bytes) -> list[bytes]:
    streams = []
    for match in _STREAM.finditer(data):
        body = match.group(1)
        try:
            streams.append(zlib.decompress(body))
        except zlib.error:
            streams.append(body)
    return streams


def extract_pdf_text(data: bytes) -> str | None:
    if not data.startswith(b"%PDF-"):
        return None
    parts: list[str] = []
    for stream in _content_streams(data):
        for match in _TJ.finditer(stream):
            parts.append(_unescape(match.group(1)))
        for match in _TJ_ARRAY.finditer(stream):
            parts.append("".join(_unescape(s) for s in _STRING.findall(match.group(1))))
    text = "\n".join(p.strip() for p in parts if p.strip())
    return text[:MAX_TEXT_CHARS] or None


def extract_text(data: bytes, content_type: str) -> str | None:
    if content_type == "application/pdf":
        return extract_pdf_text(data)
    return None
