from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from claim_service.ai.claim_classification import ClaimCategory, Severity
from claim_service.domain.lifecycle import ClaimStatus, RiskLevel


class ClaimCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: str = Field(min_length=1, max_length=36)
    incident_date: date
    incident_location: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=20, max_length=2000)
    claimed_amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    fir_number: str | None = Field(default=None, pattern=r"^[A-Za-z0-9/-]{3,30}$")


class TransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    to_status: ClaimStatus
    reason: str | None = Field(default=None, max_length=500)


class Classification(BaseModel):
    category: ClaimCategory
    severity: Severity
    confidence: float
    source: str


class FraudInfo(BaseModel):
    review_required: bool
    score: int | None
    risk_level: RiskLevel | None
    signals: list[str]


class ClaimOut(BaseModel):
    id: str
    claim_number: str
    customer_id: str
    policy_id: str
    policy_number: str
    incident_date: date
    incident_location: str
    description: str
    claimed_amount: Decimal
    fir_number: str | None
    status: ClaimStatus
    classification: Classification
    fraud: FraudInfo | None  # None for customers (BR-CLM-017)
    has_fir_document: bool
    created_at: datetime
    updated_at: datetime


class HistoryEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    from_status: ClaimStatus | None
    to_status: ClaimStatus
    actor_id: str
    actor_role: str
    reason: str | None
    created_at: datetime


# --- Adjuster copilot (BR-CLM-018 … BR-CLM-025) ---------------------------------------------------------------------

class AssistantProduct(StrEnum):
    CAR = "CAR"
    TWO_WHEELER = "TWO_WHEELER"


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=5, max_length=1000)
    claim_id: str | None = Field(default=None, min_length=1, max_length=36)
    product: AssistantProduct | None = None


class Citation(BaseModel):
    number: int
    chunk_id: str
    source_id: str
    title: str
    section: str
    version: str
    effective_date: date
    excerpt: str
    score: float


class AssistantAnswer(BaseModel):
    answer: str
    supported: bool
    citations: list[Citation]
    source: str
    claim_id: str | None
