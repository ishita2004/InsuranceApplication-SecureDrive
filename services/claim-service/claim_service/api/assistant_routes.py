from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from claim_service import application
from claim_service.schemas import AskRequest, AssistantAnswer
from insurance_shared.db import get_session
from insurance_shared.security import Principal, Role, require_roles

router = APIRouter(prefix="/api/v1/assistant", tags=["assistant"])


@router.post("/ask", response_model=AssistantAnswer)
def ask(
    body: AskRequest,
    request: Request,
    principal: Principal = Depends(require_roles(Role.ADJUSTER, Role.ADMIN)),  # BR-CLM-018
    session: Session = Depends(get_session),
) -> AssistantAnswer:
    state = request.app.state
    return application.ask_assistant(session, principal, body, retriever=state.retriever, agent=state.copilot)
