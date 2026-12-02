from datetime import UTC, date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from policy_service.domain.rules import CoverageType, PolicyStatus, VehicleType

REGISTRATION_PATTERN = r"^[A-Z]{2}[0-9]{1,2}[A-Z]{0,3}[0-9]{4}$"


class Vehicle(BaseModel):
    model_config = ConfigDict(extra="forbid")

    registration_number: str = Field(pattern=REGISTRATION_PATTERN)
    make: str = Field(min_length=1, max_length=50)
    model: str = Field(min_length=1, max_length=50)
    year: int = Field(ge=1990)
    vehicle_type: VehicleType

    @field_validator("registration_number", mode="before")
    @classmethod
    def normalise_registration(cls, value: object) -> object:
        return value.replace(" ", "").replace("-", "").upper() if isinstance(value, str) else value

    @field_validator("year")
    @classmethod
    def not_in_future(cls, value: int) -> int:
        if value > datetime.now(UTC).year:
            raise ValueError("vehicle year cannot be in the future")
        return value


class QuoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vehicle: Vehicle
    coverage_type: CoverageType
    sum_insured: Decimal = Field(ge=Decimal("10000"), le=Decimal("50000000"), decimal_places=2)


class PurchaseRequest(QuoteRequest):
    start_date: date | None = None


class CancelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=200)


class QuoteResponse(BaseModel):
    premium: Decimal
    sum_insured: Decimal
    breakdown: dict[str, Decimal]


class PolicyOut(BaseModel):
    id: str
    policy_number: str
    customer_id: str
    vehicle: Vehicle
    coverage_type: CoverageType
    sum_insured: Decimal
    premium: Decimal
    start_date: date
    end_date: date
    status: PolicyStatus
    renewal_count: int
    cancellation_reason: str | None
    cancelled_at: datetime | None
    created_at: datetime
    updated_at: datetime
