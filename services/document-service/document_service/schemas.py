from datetime import datetime

from pydantic import BaseModel

from document_service.ai.document_validation import ValidationIssue, ValidationStatus
from document_service.domain.files import DocType


class ValidationOut(BaseModel):
    status: ValidationStatus
    issues: list[ValidationIssue]
    confidence: float
    source: str


class DocumentOut(BaseModel):
    id: str
    claim_id: str
    customer_id: str
    doc_type: DocType
    filename: str
    content_type: str
    size_bytes: int
    sha256: str
    validation: ValidationOut
    created_at: datetime
