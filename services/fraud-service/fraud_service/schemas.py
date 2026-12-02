from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from fraud_service.ai.fraud_detection import FraudSignal, RiskLevel


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(min_length=1, max_length=36)


class AssessmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    claim_id: str
    score: int
    risk_level: RiskLevel
    signals: list[FraudSignal]
    narrative: str | None
    source: str
    trigger: str
    created_at: datetime
