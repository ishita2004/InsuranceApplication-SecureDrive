import pytest

from document_service.domain.files import detect_content_type, ensure_size, sanitize_filename
from document_service.extraction import extract_pdf_text, extract_text
from document_service.storage import LocalStorage
from insurance_shared.errors import (
    BusinessRuleViolation,
    DomainError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)
from insurance_shared.testing import make_jpeg, make_pdf, make_png


@pytest.mark.parametrize(
    ("data", "expected"),
    [(make_pdf(["x"]), ("application/pdf", "pdf")), (make_jpeg(), ("image/jpeg", "jpg")),
     (make_png(), ("image/png", "png"))],
)
def test_detect_content_type(data, expected):
    """TS-DOC-001 / BR-DOC-003"""
    assert detect_content_type(data) == expected


@pytest.mark.parametrize("data", [b"MZ\x90\x00 windows exe", b"<html><script>", b"GIF89a", b"PK\x03\x04zip"])
def test_detect_content_type_rejects_others(data):
    with pytest.raises(UnsupportedMediaTypeError) as exc:
        detect_content_type(data)
    assert exc.value.code == "UNSUPPORTED_FILE_TYPE"


def test_size_limits():
    """BR-DOC-004"""
    ensure_size(1, 10)
    ensure_size(10, 10)
    with pytest.raises(PayloadTooLargeError):
        ensure_size(11, 10)
    with pytest.raises(BusinessRuleViolation) as exc:
        ensure_size(0, 10)
    assert exc.value.code == "EMPTY_FILE"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("../../etc/passwd.pdf", "passwd.pdf"), ("C:\\Windows\\evil.pdf", "evil.pdf"),
     ("my fir (1).pdf", "my_fir__1_.pdf"), ("...", "document.pdf"), (None, "document.pdf"),
     ("a" * 300 + ".pdf", "a" * 100)],
)
def test_sanitize_filename(raw, expected):
    """TS-DOC-002 / BR-DOC-005"""
    assert sanitize_filename(raw, "pdf") == expected


def test_storage_rejects_escape(tmp_path):
    """TS-DOC-002 / BR-DOC-005"""
    storage = LocalStorage(tmp_path)
    storage.save("claim/doc.pdf", b"data", "application/pdf")
    assert (tmp_path / "claim" / "doc.pdf").read_bytes() == b"data"
    with pytest.raises(DomainError):
        storage.path_for("../outside.pdf")


def test_extract_pdf_text():
    """TS-DOC-003"""
    assert extract_pdf_text(make_pdf(["FIRST INFORMATION REPORT", "FIR No (12/2026)"])) == \
        "FIRST INFORMATION REPORT\nFIR No (12/2026)"
    assert extract_pdf_text(make_pdf(["compressed text"], compress=True)) == "compressed text"
    assert extract_pdf_text(b"not a pdf") is None
    assert extract_text(make_jpeg(), "image/jpeg") is None
