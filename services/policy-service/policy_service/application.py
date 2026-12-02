"""Policy use cases: orchestrate domain rules + persistence. Events are published by the API layer after commit."""

import logging
import secrets
from datetime import UTC, date, datetime

from sqlalchemy.orm import Session

from insurance_shared.errors import ConflictError, ForbiddenError, NotFoundError
from insurance_shared.security import Principal, Role
from policy_service import repository
from policy_service.domain.rules import (
    CoverageType,
    PolicyStatus,
    VehicleType,
    calculate_premium,
    effective_status,
    ensure_cancellable,
    ensure_valid_start_date,
    renewal_term,
    term_end,
)
from policy_service.models import Policy
from policy_service.schemas import PolicyOut, PurchaseRequest, QuoteRequest, QuoteResponse, Vehicle

logger = logging.getLogger(__name__)


def today() -> date:
    return datetime.now(UTC).date()


def _policy_number(on: date) -> str:
    return f"POL-{on.year}-{secrets.token_hex(4).upper()}"


def refresh_status(policy: Policy, on: date) -> Policy:
    # BR-POL-005: expiry is evaluated lazily whenever a policy is loaded.
    new_status = effective_status(PolicyStatus(policy.status), policy.end_date, on)
    if new_status != policy.status:
        logger.info("policy.expired", extra={"policy_id": policy.id})
        policy.status = new_status.value
    return policy


def to_out(policy: Policy) -> PolicyOut:
    return PolicyOut(
        id=policy.id, policy_number=policy.policy_number, customer_id=policy.customer_id,
        vehicle=Vehicle(
            registration_number=policy.registration_number, make=policy.vehicle_make, model=policy.vehicle_model,
            year=policy.vehicle_year, vehicle_type=policy.vehicle_type,
        ),
        coverage_type=policy.coverage_type, sum_insured=policy.sum_insured, premium=policy.premium,
        start_date=policy.start_date, end_date=policy.end_date, status=policy.status,
        renewal_count=policy.renewal_count, cancellation_reason=policy.cancellation_reason,
        cancelled_at=policy.cancelled_at, created_at=policy.created_at, updated_at=policy.updated_at,
    )


def quote(request: QuoteRequest, on: date) -> QuoteResponse:
    result = calculate_premium(
        request.sum_insured, request.coverage_type, request.vehicle.vehicle_type, request.vehicle.year, on
    )
    return QuoteResponse(
        premium=result.premium, sum_insured=request.sum_insured,
        breakdown={"base_rate": result.base_rate, "age_factor": result.age_factor, "type_factor": result.type_factor},
    )


def purchase(session: Session, principal: Principal, request: PurchaseRequest, on: date) -> Policy:
    start = request.start_date or on
    ensure_valid_start_date(start, on)
    # BR-POL-003: one live policy per vehicle.
    for existing in repository.policies_for_vehicle(session, request.vehicle.registration_number):
        if refresh_status(existing, on).status == PolicyStatus.ACTIVE:
            raise ConflictError("Vehicle already has an active policy", code="VEHICLE_ALREADY_INSURED")
    premium = calculate_premium(
        request.sum_insured, request.coverage_type, request.vehicle.vehicle_type, request.vehicle.year, start
    ).premium
    policy = repository.add(session, Policy(
        policy_number=_policy_number(on), customer_id=principal.id,
        registration_number=request.vehicle.registration_number, vehicle_make=request.vehicle.make,
        vehicle_model=request.vehicle.model, vehicle_year=request.vehicle.year,
        vehicle_type=request.vehicle.vehicle_type.value, coverage_type=request.coverage_type.value,
        sum_insured=request.sum_insured, premium=premium, start_date=start, end_date=term_end(start),
        status=PolicyStatus.ACTIVE.value, renewal_count=0,
    ))
    logger.info("policy.purchased", extra={"policy_id": policy.id, "customer_id": principal.id})
    return policy


def get_visible(session: Session, principal: Principal, policy_id: str, on: date) -> Policy:
    policy = repository.get(session, policy_id)
    # BR-POL-011: other customers' policies are reported as not found.
    if policy is None or (not principal.is_staff and policy.customer_id != principal.id):
        raise NotFoundError("Policy not found", code="POLICY_NOT_FOUND")
    return refresh_status(policy, on)


def list_visible(session: Session, principal: Principal, status: PolicyStatus | None, on: date) -> list[Policy]:
    policies = repository.list_policies(session, None if principal.is_staff else principal.id)
    refreshed = [refresh_status(p, on) for p in policies]
    return [p for p in refreshed if status is None or p.status == status]


def cancel(session: Session, principal: Principal, policy_id: str, reason: str, on: date) -> Policy:
    policy = get_visible(session, principal, policy_id, on)
    if principal.is_staff and principal.role != Role.ADMIN:
        raise ForbiddenError("Only the owner or an admin can cancel a policy")
    ensure_cancellable(PolicyStatus(policy.status))
    policy.status = PolicyStatus.CANCELLED.value
    policy.cancellation_reason = reason
    policy.cancelled_at = datetime.now(UTC)
    session.flush()
    logger.info("policy.cancelled", extra={"policy_id": policy.id})
    return policy


def renew(session: Session, principal: Principal, policy_id: str, on: date) -> Policy:
    policy = get_visible(session, principal, policy_id, on)
    if policy.customer_id != principal.id:
        raise ForbiddenError("Only the policy owner can renew")
    new_start, new_end = renewal_term(PolicyStatus(policy.status), policy.end_date, on)
    policy.premium = calculate_premium(
        policy.sum_insured, CoverageType(policy.coverage_type), VehicleType(policy.vehicle_type),
        policy.vehicle_year, new_start,
    ).premium  # BR-POL-010
    if policy.status == PolicyStatus.EXPIRED:
        policy.start_date = new_start
    policy.end_date = new_end
    policy.status = PolicyStatus.ACTIVE.value
    policy.renewal_count += 1
    session.flush()
    logger.info("policy.renewed", extra={"policy_id": policy.id, "renewal_count": policy.renewal_count})
    return policy
