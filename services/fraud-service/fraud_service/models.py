from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Date, Integer, Numeric, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from insurance_shared.db import ProcessedEventMixin, UTCDateTime, new_id, utcnow


class Base(DeclarativeBase):
    pass


class ClaimFacts(Base):
    __tablename__ = "claim_facts"

    claim_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    customer_id: Mapped[str] = mapped_column(String(36), index=True)
    claimed_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    sum_insured: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    policy_start_date: Mapped[date] = mapped_column(Date)
    incident_date: Mapped[date] = mapped_column(Date)
    reported_at: Mapped[datetime] = mapped_column(UTCDateTime)
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(32))
    fir_number: Mapped[str | None] = mapped_column(String(30), nullable=True)
    prior_claims_count: Mapped[int] = mapped_column(Integer, default=0)
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class FraudAssessment(Base):
    __tablename__ = "fraud_assessments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    claim_id: Mapped[str] = mapped_column(String(36), index=True)
    score: Mapped[int] = mapped_column(Integer)
    risk_level: Mapped[str] = mapped_column(String(8))
    signals: Mapped[list[dict[str, object]]] = mapped_column(JSON, default=list)
    narrative: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(16))
    trigger: Mapped[str] = mapped_column(String(8))
    requested_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class ProcessedEvent(ProcessedEventMixin, Base):
    __tablename__ = "processed_events"
