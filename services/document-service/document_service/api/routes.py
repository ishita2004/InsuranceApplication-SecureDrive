from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from document_service import application
from document_service.domain.files import DocType
from document_service.schemas import DocumentOut
from insurance_shared.db import get_session
from insurance_shared.errors import PayloadTooLargeError
from insurance_shared.events import Event
from insurance_shared.security import Principal, Role, get_current_principal, require_roles

router = APIRouter(prefix="/api/v1", tags=["documents"])


@router.post("/claims/{claim_id}/documents", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def upload_document(
    claim_id: str,
    request: Request,
    doc_type: DocType = Form(...),
    file: UploadFile = File(...),
    principal: Principal = Depends(require_roles(Role.CUSTOMER)),
    session: Session = Depends(get_session),
) -> DocumentOut:
    state = request.app.state
    limit = state.settings.max_upload_bytes
    data = file.file.read(limit + 1)  # read at most one byte past the limit (BR-DOC-004)
    if len(data) > limit:
        raise PayloadTooLargeError(f"File exceeds {limit} bytes", code="FILE_TOO_LARGE")
    document = application.upload(
        session, principal, claim_id, doc_type, file.filename, data,
        claims=state.claim_client, storage=state.storage, agent=state.validator, settings=state.settings,
    )
    session.commit()
    out = application.to_out(document)
    # BR-DOC-010
    state.event_bus.publish(Event.create("document.uploaded", {
        "document_id": document.id, "claim_id": document.claim_id, "customer_id": document.customer_id,
        "doc_type": document.doc_type, "validation_status": document.validation_status,
        "issues": [i.code for i in out.validation.issues],
    }, producer="document-service"))
    return out


@router.get("/claims/{claim_id}/documents", response_model=list[DocumentOut])
def list_documents(
    claim_id: str, principal: Principal = Depends(get_current_principal), session: Session = Depends(get_session)
) -> list[DocumentOut]:
    return [application.to_out(d) for d in application.list_for_claim(session, principal, claim_id)]


@router.get("/documents/{document_id}", response_model=DocumentOut)
def get_document(
    document_id: str, principal: Principal = Depends(get_current_principal), session: Session = Depends(get_session)
) -> DocumentOut:
    return application.to_out(application.get_visible(session, principal, document_id))


@router.get("/documents/{document_id}/content", response_class=Response)
def download_document(
    document_id: str,
    request: Request,
    principal: Principal = Depends(get_current_principal),
    session: Session = Depends(get_session),
) -> Response:
    document = application.get_visible(session, principal, document_id)
    data = request.app.state.storage.load(document.storage_key)
    # SEC-06: always a download, never rendered inline.
    return Response(data, media_type=document.content_type, headers={
        "Content-Disposition": content_disposition(document.filename),
        "X-Content-Type-Options": "nosniff",
    })


def content_disposition(filename: str) -> str:
    quoted = quote(filename)
    if quoted != filename:
        return f"attachment; filename*=utf-8''{quoted}"
    return f'attachment; filename="{filename}"'
