from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, Date, Float, Integer, Numeric, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from insurance_shared.db import ProcessedEventMixin, UTCDateTime, new_id, utcnow


class Base(DeclarativeBase):
    pass


class Claim(Base):
    __tablename__ = "claims"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    claim_number: Mapped[str] = mapped_column(String(20), unique=True)
    customer_id: Mapped[str] = mapped_column(String(36), index=True)
    policy_id: Mapped[str] = mapped_column(String(36), index=True)
    policy_number: Mapped[str] = mapped_column(String(20))
    sum_insured: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    incident_date: Mapped[date] = mapped_column(Date)
    incident_location: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    claimed_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    fir_number: Mapped[str | None] = mapped_column(String(30), nullable=True)
    status: Mapped[str] = mapped_column(String(16))
    category: Mapped[str] = mapped_column(String(32))
    severity: Mapped[str] = mapped_column(String(8))
    classification_confidence: Mapped[float] = mapped_column(Float)
    classification_source: Mapped[str] = mapped_column(String(16))
    fraud_review_required: Mapped[bool] = mapped_column(Boolean, default=False)
    fraud_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fraud_risk_level: Mapped[str | None] = mapped_column(String(8), nullable=True)
    fraud_signals: Mapped[list[str]] = mapped_column(JSON, default=list)
    has_fir_document: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class ClaimStatusHistory(Base):
    __tablename__ = "claim_status_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    claim_id: Mapped[str] = mapped_column(String(36), index=True)
    from_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    to_status: Mapped[str] = mapped_column(String(16))
    actor_id: Mapped[str] = mapped_column(String(64))
    actor_role: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class ProcessedEvent(ProcessedEventMixin, Base):
    __tablename__ = "processed_events"
