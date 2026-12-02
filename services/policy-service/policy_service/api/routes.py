from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from insurance_shared.db import get_session
from insurance_shared.events import Event
from insurance_shared.security import Principal, Role, get_current_principal, require_roles
from policy_service import application
from policy_service.domain.rules import PolicyStatus
from policy_service.models import Policy
from policy_service.schemas import CancelRequest, PolicyOut, PurchaseRequest, QuoteRequest, QuoteResponse

router = APIRouter(prefix="/api/v1/policies", tags=["policies"])


def _publish(request: Request, event_type: str, policy: Policy, **extra: object) -> None:
    # BR-POL-012: published after the transaction commits.
    payload = {"policy_id": policy.id, "policy_number": policy.policy_number, "customer_id": policy.customer_id}
    payload.update(extra)
    request.app.state.event_bus.publish(Event.create(event_type, payload, producer="policy-service"))


@router.post("/quote", response_model=QuoteResponse)
def quote(body: QuoteRequest, _: Principal = Depends(require_roles(Role.CUSTOMER))) -> QuoteResponse:
    return application.quote(body, application.today())


@router.post("", response_model=PolicyOut, status_code=status.HTTP_201_CREATED)
def purchase(
    body: PurchaseRequest,
    request: Request,
    principal: Principal = Depends(require_roles(Role.CUSTOMER)),
    session: Session = Depends(get_session),
) -> PolicyOut:
    policy = application.purchase(session, principal, body, application.today())
    session.commit()
    _publish(request, "policy.purchased", policy, coverage_type=policy.coverage_type, premium=policy.premium,
             sum_insured=policy.sum_insured, start_date=policy.start_date, end_date=policy.end_date)
    return application.to_out(policy)


@router.get("", response_model=list[PolicyOut])
def list_policies(
    status_filter: PolicyStatus | None = Query(default=None, alias="status"),
    principal: Principal = Depends(get_current_principal),
    session: Session = Depends(get_session),
) -> list[PolicyOut]:
    policies = application.list_visible(session, principal, status_filter, application.today())
    return [application.to_out(p) for p in policies]


@router.get("/{policy_id}", response_model=PolicyOut)
def get_policy(
    policy_id: str, principal: Principal = Depends(get_current_principal), session: Session = Depends(get_session)
) -> PolicyOut:
    return application.to_out(application.get_visible(session, principal, policy_id, application.today()))


@router.post("/{policy_id}/cancel", response_model=PolicyOut)
def cancel_policy(
    policy_id: str,
    body: CancelRequest,
    request: Request,
    principal: Principal = Depends(get_current_principal),
    session: Session = Depends(get_session),
) -> PolicyOut:
    policy = application.cancel(session, principal, policy_id, body.reason, application.today())
    session.commit()
    _publish(request, "policy.cancelled", policy, reason=policy.cancellation_reason)
    return application.to_out(policy)


@router.post("/{policy_id}/renew", response_model=PolicyOut)
def renew_policy(
    policy_id: str,
    request: Request,
    principal: Principal = Depends(get_current_principal),
    session: Session = Depends(get_session),
) -> PolicyOut:
    policy = application.renew(session, principal, policy_id, application.today())
    session.commit()
    _publish(request, "policy.renewed", policy, end_date=policy.end_date, premium=policy.premium)
    return application.to_out(policy)
