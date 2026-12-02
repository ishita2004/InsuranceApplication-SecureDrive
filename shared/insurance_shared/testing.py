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


# ---- Azure fakes (tests only) ---------------------------------------------------------------------------------------

class FakeBlobContainer:
    """In-memory stand-in for azure.storage.blob.ContainerClient (the methods the platform uses)."""

    def __init__(self, name: str = "container", fail: Exception | None = None) -> None:
        self.container_name = name
        self.blobs: dict[str, tuple[bytes, object]] = {}
        self.fail = fail
        self.created = 0

    def create_container(self) -> None:
        from azure.core.exceptions import ResourceExistsError

        self.created += 1
        if self.created > 1:
            raise ResourceExistsError("exists")

    def upload_blob(self, name, data, overwrite=False, content_settings=None):  # type: ignore[no-untyped-def]
        from azure.core.exceptions import ResourceExistsError

        if self.fail:
            raise self.fail
        if name in self.blobs and not overwrite:
            raise ResourceExistsError("blob exists")
        self.blobs[name] = (bytes(data), content_settings)

    def download_blob(self, name):  # type: ignore[no-untyped-def]
        from types import SimpleNamespace

        from azure.core.exceptions import ResourceNotFoundError

        if self.fail:
            raise self.fail
        if name not in self.blobs:
            raise ResourceNotFoundError("missing")
        data = self.blobs[name][0]
        return SimpleNamespace(readall=lambda: data)

    def list_blobs(self, name_starts_with: str | None = None):  # type: ignore[no-untyped-def]
        from types import SimpleNamespace

        return [SimpleNamespace(name=n, size=len(d)) for n, (d, _) in sorted(self.blobs.items())
                if name_starts_with is None or n.startswith(name_starts_with)]


class FakeLLMServer:
    """Local HTTP stand-in for Microsoft Foundry: `anthropic` (Claude Messages API under /anthropic/) or
    `azure_openai` (chat completions). Returns `payload` as the model's structured JSON answer."""

    def __init__(self, kind: str, payload: dict | None = None, *, status: int = 200, refusal: bool = False,
                 truncated: bool = False) -> None:
        import json
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        self.kind, self.payload, self.status = kind, payload or {}, status
        self.refusal, self.truncated = refusal, truncated
        self.requests: list[dict] = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                fake.requests.append({"path": self.path, "headers": dict(self.headers), "body": body})
                data = json.dumps(fake._response(body)).encode()
                self.send_response(fake.status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args: object) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        root = f"http://127.0.0.1:{self.server.server_port}"
        self.url = f"{root}/anthropic/" if kind == "anthropic" else root
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def _response(self, body: dict) -> dict:
        import json

        if self.status != 200:
            if self.kind == "anthropic":
                return {"type": "error", "error": {"type": "authentication_error", "message": "denied"}}
            return {"error": {"code": str(self.status), "message": "Access denied"}}
        text = json.dumps(self.payload)
        if self.kind == "anthropic":
            return {"id": "msg_1", "type": "message", "role": "assistant", "model": body["model"],
                    "content": [{"type": "text", "text": text}],
                    "stop_reason": "refusal" if self.refusal else "end_turn", "stop_sequence": None,
                    "usage": {"input_tokens": 1000, "output_tokens": 100}}
        return {"id": "chatcmpl-1", "object": "chat.completion", "created": 1, "model": "gpt-5-nano",
                "choices": [{"index": 0, "finish_reason": "length" if self.truncated else "stop", "message": {
                    "role": "assistant", "refusal": "I can't help with that" if self.refusal else None,
                    "content": None if self.refusal else text}}],
                "usage": {"prompt_tokens": 2000, "completion_tokens": 500, "total_tokens": 2500}}

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
