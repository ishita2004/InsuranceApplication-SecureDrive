"""Document use cases."""

import hashlib
import logging
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from document_service import repository
from document_service.ai.document_validation import DocumentValidationAgent, DocumentValidationInput
from document_service.clients import ClaimGateway
from document_service.config import Settings
from document_service.domain.files import DocType, detect_content_type, ensure_size, sanitize_filename
from document_service.extraction import extract_text
from document_service.models import Document
from document_service.schemas import DocumentOut, ValidationOut
from document_service.storage import StorageBackend
from insurance_shared.db import new_id
from insurance_shared.errors import ConflictError, NotFoundError
from insurance_shared.security import Principal

logger = logging.getLogger(__name__)


def to_out(document: Document) -> DocumentOut:
    return DocumentOut(
        id=document.id, claim_id=document.claim_id, customer_id=document.customer_id, doc_type=document.doc_type,
        filename=document.filename, content_type=document.content_type, size_bytes=document.size_bytes,
        sha256=document.sha256, created_at=document.created_at,
        validation=ValidationOut(
            status=document.validation_status, issues=document.validation_issues,
            confidence=document.validation_confidence, source=document.validation_source,
        ),
    )


def upload(
    session: Session,
    principal: Principal,
    claim_id: str,
    doc_type: DocType,
    filename: str | None,
    data: bytes,
    *,
    claims: ClaimGateway,
    storage: StorageBackend,
    agent: DocumentValidationAgent,
    settings: Settings,
) -> Document:
    claim = claims.get_claim(claim_id, principal.token)
    # BR-DOC-001
    if claim is None or claim.customer_id != principal.id:
        raise NotFoundError("Claim not found", code="CLAIM_NOT_FOUND")
    # BR-DOC-002
    if claim.status == "CLOSED":
        raise ConflictError("Documents cannot be added to a closed claim", code="CLAIM_CLOSED")
    ensure_size(len(data), settings.max_upload_bytes)
    content_type, extension = detect_content_type(data)
    sha256 = hashlib.sha256(data).hexdigest()
    # BR-DOC-006 / BR-DOC-007
    if repository.hash_exists(session, sha256, claim_id, same_claim=True):
        raise ConflictError("This file was already uploaded to the claim", code="DUPLICATE_DOCUMENT")
    if repository.count_for_claim(session, claim_id) >= settings.max_documents_per_claim:
        raise ConflictError("Document limit reached for this claim", code="DOCUMENT_LIMIT_REACHED")

    # BR-DOC-008 / BR-DOC-011
    validation = agent.validate(DocumentValidationInput(
        doc_type=doc_type.value, content_type=content_type, size_bytes=len(data),
        extracted_text=extract_text(data, content_type), claim_fir_number=claim.fir_number,
        claimed_amount=claim.claimed_amount,
        hash_seen_on_other_claim=repository.hash_exists(session, sha256, claim_id, same_claim=False),
        reference_date=datetime.now(UTC).date(),
    ))
    document_id = new_id()
    storage_key = f"{claim_id}/{document_id}.{extension}"
    storage.save(storage_key, data, content_type)
    document = repository.add(session, Document(
        id=document_id, claim_id=claim_id, customer_id=principal.id, doc_type=doc_type.value,
        filename=sanitize_filename(filename, extension), content_type=content_type, size_bytes=len(data),
        sha256=sha256, storage_key=storage_key, validation_status=validation.status.value,
        validation_issues=[i.model_dump(mode="json") for i in validation.issues],
        validation_confidence=validation.confidence, validation_source=validation.source,
    ))
    logger.info("document.uploaded", extra={
        "document_id": document.id, "claim_id": claim_id, "doc_type": doc_type.value,
        "validation_status": validation.status.value, "size_bytes": len(data),
    })
    return document


def get_visible(session: Session, principal: Principal, document_id: str) -> Document:
    document = repository.get(session, document_id)
    # BR-DOC-009
    if document is None or (not principal.is_staff and document.customer_id != principal.id):
        raise NotFoundError("Document not found", code="DOCUMENT_NOT_FOUND")
    return document


def list_for_claim(session: Session, principal: Principal, claim_id: str) -> list[Document]:
    return repository.for_claim(session, claim_id, None if principal.is_staff else principal.id)
