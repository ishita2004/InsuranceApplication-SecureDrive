from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from fraud_service import application
from fraud_service.schemas import AnalyzeRequest, AssessmentOut
from insurance_shared.db import get_session
from insurance_shared.security import Principal, Role, require_roles

router = APIRouter(prefix="/api/v1/fraud", tags=["fraud"])
staff_only = require_roles(Role.ADJUSTER, Role.ADMIN)  # BR-FRD-005


@router.post("/analyze", response_model=AssessmentOut, status_code=status.HTTP_201_CREATED)
def analyze(
    body: AnalyzeRequest,
    request: Request,
    principal: Principal = Depends(staff_only),
    session: Session = Depends(get_session),
) -> AssessmentOut:
    facts = application.get_facts(session, body.claim_id)
    assessment = application.assess(session, request.app.state.agent, facts, "MANUAL", requested_by=principal.id)
    session.commit()
    request.app.state.event_bus.publish(application.assessed_event(assessment, facts.customer_id))
    return AssessmentOut.model_validate(assessment)


@router.get("/assessments/{claim_id}", response_model=AssessmentOut)
def latest_assessment(
    claim_id: str, _: Principal = Depends(staff_only), session: Session = Depends(get_session)
) -> AssessmentOut:
    return AssessmentOut.model_validate(application.latest(session, claim_id))


@router.get("/assessments/{claim_id}/history", response_model=list[AssessmentOut])
def assessment_history(
    claim_id: str, _: Principal = Depends(staff_only), session: Session = Depends(get_session)
) -> list[AssessmentOut]:
    return [AssessmentOut.model_validate(a) for a in application.history(session, claim_id)]
