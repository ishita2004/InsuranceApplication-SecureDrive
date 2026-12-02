from insurance_shared.security import Role
from insurance_shared.testing import auth_header, make_jpeg, make_pdf, make_token

FIR_PDF = make_pdf(["FIRST INFORMATION REPORT", "FIR No: FIR/77/2026", "Police Station: Kothrud, Pune"])


def test_upload_fir_pdf(upload, bus, storage, claim_id, customer_id):
    """TS-DOC-005 / AC-DOC-001 / BR-DOC-008, BR-DOC-010"""
    document = upload(claim_id, "FIR", FIR_PDF, filename="fir scan.pdf", content_type="application/octet-stream")

    assert document["content_type"] == "application/pdf"  # detected, not declared
    assert document["filename"] == "fir_scan.pdf"
    assert document["customer_id"] == customer_id
    assert document["validation"]["status"] == "VALID" and document["validation"]["issues"] == []
    stored = list((storage.root / claim_id).iterdir())
    assert [p.name for p in stored] == [f"{document['id']}.pdf"]
    assert stored[0].read_bytes() == FIR_PDF
    [event] = bus.of_type("document.uploaded")
    assert event.payload == {"document_id": document["id"], "claim_id": claim_id, "customer_id": customer_id,
                             "doc_type": "FIR", "validation_status": "VALID", "issues": []}


def test_scanned_fir_needs_review(upload, claim_id):
    """AC-DOC-008"""
    document = upload(claim_id, "FIR", make_jpeg(), filename="fir.jpg", content_type="image/jpeg")
    assert document["validation"]["status"] == "NEEDS_REVIEW"
    assert [i["code"] for i in document["validation"]["issues"]] == ["TEXT_NOT_EXTRACTABLE"]


def test_upload_rejections(upload, claims, customer_id, claim_id, settings):
    """TS-DOC-006 / AC-DOC-002…007 / BR-DOC-001…007"""
    exe = b"MZ\x90\x00" + bytes(4000)
    assert upload(claim_id, "FIR", exe, filename="fir.pdf", expected=415)["error"]["code"] == "UNSUPPORTED_FILE_TYPE"
    too_big = make_jpeg(settings.max_upload_bytes)
    assert upload(claim_id, "PHOTO", too_big, expected=413)["error"]["code"] == "FILE_TOO_LARGE"
    assert upload(claim_id, "PHOTO", b"", expected=422)["error"]["code"] == "EMPTY_FILE"
    assert upload(claim_id, "SELFIE", make_jpeg(), expected=422)["error"]["code"] == "VALIDATION_ERROR"

    upload(claim_id, "PHOTO", make_jpeg(seed=1), filename="a.jpg")
    duplicate = upload(claim_id, "PHOTO", make_jpeg(seed=1), filename="b.jpg", expected=409)
    assert duplicate["error"]["code"] == "DUPLICATE_DOCUMENT"

    upload(claim_id, "PHOTO", make_jpeg(seed=2))
    upload(claim_id, "PHOTO", make_jpeg(seed=3))
    limit = upload(claim_id, "PHOTO", make_jpeg(seed=4), expected=409)
    assert limit["error"]["code"] == "DOCUMENT_LIMIT_REACHED"

    foreign = claims.add("another-customer")
    assert upload(foreign, "PHOTO", make_jpeg(), expected=404)["error"]["code"] == "CLAIM_NOT_FOUND"
    assert upload("unknown", "PHOTO", make_jpeg(), expected=404)["error"]["code"] == "CLAIM_NOT_FOUND"
    closed = claims.add(customer_id, status="CLOSED")
    assert upload(closed, "PHOTO", make_jpeg(), expected=409)["error"]["code"] == "CLAIM_CLOSED"
    adjuster = auth_header(make_token(Role.ADJUSTER))
    assert upload(claim_id, "PHOTO", make_jpeg(seed=9), headers=adjuster, expected=403)


def test_path_traversal_filename_is_neutralised(upload, storage, claim_id):
    """AC-DOC-004"""
    document = upload(claim_id, "FIR", FIR_PDF, filename="../../etc/passwd.pdf")
    assert document["filename"] == "passwd.pdf"
    assert all(p.is_relative_to(storage.root) for p in storage.root.rglob("*"))


def test_cross_claim_duplicate_flagged(upload, claims, customer_id, claim_id):
    """TS-DOC-008 / BR-DOC-011"""
    upload(claim_id, "PHOTO", make_jpeg(seed=5))
    other_claim = claims.add(customer_id)
    document = upload(other_claim, "PHOTO", make_jpeg(seed=5))
    assert document["validation"]["status"] == "NEEDS_REVIEW"
    assert [i["code"] for i in document["validation"]["issues"]] == ["DUPLICATE_ACROSS_CLAIMS"]


def test_read_access_and_download(client, upload, claim_id, customer_headers):
    """TS-DOC-007 / AC-DOC-009, AC-DOC-010, AC-DOC-011 / BR-DOC-009"""
    document = upload(claim_id, "FIR", FIR_PDF)
    other = auth_header(make_token(Role.CUSTOMER))
    adjuster = auth_header(make_token(Role.ADJUSTER))

    assert client.get(f"/api/v1/documents/{document['id']}", headers=other).status_code == 404
    assert client.get(f"/api/v1/documents/{document['id']}/content", headers=other).status_code == 404
    assert client.get(f"/api/v1/claims/{claim_id}/documents", headers=other).json() == []

    content = client.get(f"/api/v1/documents/{document['id']}/content", headers=customer_headers)
    assert content.status_code == 200 and content.content == FIR_PDF
    assert content.headers["content-type"] == "application/pdf"
    assert content.headers["content-disposition"].startswith("attachment")
    assert content.headers["x-content-type-options"] == "nosniff"

    listed = client.get(f"/api/v1/claims/{claim_id}/documents", headers=adjuster).json()
    assert [d["id"] for d in listed] == [document["id"]]
    assert client.get(f"/api/v1/documents/{document['id']}", headers=adjuster).status_code == 200
    assert client.get("/api/v1/documents/missing", headers=adjuster).json()["error"]["code"] == "DOCUMENT_NOT_FOUND"
