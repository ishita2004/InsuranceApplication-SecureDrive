from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from customer_service import application
from customer_service.schemas import (
    CustomerOut,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    StaffCreateRequest,
    TokenResponse,
)
from insurance_shared.db import get_session
from insurance_shared.events import Event
from insurance_shared.security import Principal, Role, get_current_principal, require_roles

router = APIRouter(prefix="/api/v1")


@router.post("/auth/register", response_model=CustomerOut, status_code=status.HTTP_201_CREATED, tags=["auth"])
def register(body: RegisterRequest, request: Request, session: Session = Depends(get_session)) -> CustomerOut:
    customer = application.register_customer(session, body)
    session.commit()
    # BR-CUS-010: publish after commit
    request.app.state.event_bus.publish(
        Event.create("customer.registered", {
            "customer_id": customer.id, "email": customer.email, "full_name": customer.full_name,
        }, producer="customer-service")
    )
    return CustomerOut.model_validate(customer)


@router.post("/auth/login", response_model=TokenResponse, tags=["auth"])
def login(body: LoginRequest, request: Request, session: Session = Depends(get_session)) -> TokenResponse:
    token, expires_in, role = application.authenticate(session, body.email, body.password, request.app.state.settings)
    return TokenResponse(access_token=token, expires_in=expires_in, role=role)


@router.get("/customers/me", response_model=CustomerOut, tags=["customers"])
def get_me(
    principal: Principal = Depends(get_current_principal), session: Session = Depends(get_session)
) -> CustomerOut:
    return CustomerOut.model_validate(application.get_customer(session, principal.id))


@router.put("/customers/me", response_model=CustomerOut, tags=["customers"])
def update_me(
    body: ProfileUpdateRequest,
    principal: Principal = Depends(get_current_principal),
    session: Session = Depends(get_session),
) -> CustomerOut:
    return CustomerOut.model_validate(application.update_profile(session, principal.id, body))


@router.get("/customers/{customer_id}", response_model=CustomerOut, tags=["customers"])
def get_customer(
    customer_id: str,
    _: Principal = Depends(require_roles(Role.ADJUSTER, Role.ADMIN)),
    session: Session = Depends(get_session),
) -> CustomerOut:
    return CustomerOut.model_validate(application.get_customer(session, customer_id))


@router.post("/admin/staff", response_model=CustomerOut, status_code=status.HTTP_201_CREATED, tags=["admin"])
def create_staff(
    body: StaffCreateRequest,
    _: Principal = Depends(require_roles(Role.ADMIN)),
    session: Session = Depends(get_session),
) -> CustomerOut:
    return CustomerOut.model_validate(application.create_staff(session, body))
