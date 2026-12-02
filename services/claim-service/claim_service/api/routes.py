from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from claim_service import application
from claim_service.domain.lifecycle import ClaimStatus
from claim_service.schemas import ClaimCreateRequest, ClaimOut, HistoryEntry, TransitionRequest
from insurance_shared.db import get_session
from insurance_shared.events import Event
from insurance_shared.security import Principal, Role, get_current_principal, require_roles

router = APIRouter(prefix="/api/v1/claims", tags=["claims"])


@router.post("", response_model=ClaimOut, status_code=status.HTTP_201_CREATED)
def submit_claim(
    body: ClaimCreateRequest,
    request: Request,
    principal: Principal = Depends(require_roles(Role.CUSTOMER)),
    session: Session = Depends(get_session),
) -> ClaimOut:
    state = request.app.state
    submission = application.submit_claim(
        session, principal, body, policies=state.policy_client, agent=state.classifier, settings=state.settings
    )
    session.commit()
    state.event_bus.publish(Event.create("claim.submitted", submission.event_payload(), producer="claim-service"))
    return application.to_out(submission.claim, principal)


@router.get("", response_model=list[ClaimOut])
def list_claims(
    status_filter: ClaimStatus | None = Query(default=None, alias="status"),
    principal: Principal = Depends(get_current_principal),
    session: Session = Depends(get_session),
) -> list[ClaimOut]:
    return [application.to_out(c, principal) for c in application.list_visible(session, principal, status_filter)]


@router.get("/{claim_id}", response_model=ClaimOut)
def get_claim(
    claim_id: str, principal: Principal = Depends(get_current_principal), session: Session = Depends(get_session)
) -> ClaimOut:
    return application.to_out(application.get_visible(session, principal, claim_id), principal)


@router.get("/{claim_id}/history", response_model=list[HistoryEntry])
def get_history(
    claim_id: str, principal: Principal = Depends(get_current_principal), session: Session = Depends(get_session)
) -> list[HistoryEntry]:
    application.get_visible(session, principal, claim_id)
    return [HistoryEntry.model_validate(h) for h in application.repository.history(session, claim_id)]


@router.post("/{claim_id}/transition", response_model=ClaimOut)
def transition_claim(
    claim_id: str,
    body: TransitionRequest,
    request: Request,
    principal: Principal = Depends(require_roles(Role.ADJUSTER, Role.ADMIN)),
    session: Session = Depends(get_session),
) -> ClaimOut:
    claim, previous = application.transition(
        session, principal, claim_id, body.to_status, body.reason, request.app.state.settings
    )
    session.commit()
    request.app.state.event_bus.publish(Event.create("claim.status_changed", {
        "claim_id": claim.id, "claim_number": claim.claim_number, "customer_id": claim.customer_id,
        "from_status": previous.value, "to_status": claim.status, "reason": body.reason,
    }, producer="claim-service"))
    return application.to_out(claim, principal)
