"""Use cases for customer-service. Orchestrates domain rules, persistence and token issuance."""

import logging
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from customer_service import repository
from customer_service.config import Settings
from customer_service.domain.rules import ensure_adult, ensure_strong_password, normalize_email
from customer_service.models import Customer
from customer_service.schemas import ProfileUpdateRequest, RegisterRequest, StaffCreateRequest
from insurance_shared.errors import AuthenticationError, ConflictError, ForbiddenError, NotFoundError
from insurance_shared.security import Role, create_access_token, hash_password, verify_password

logger = logging.getLogger(__name__)

# A precomputed hash lets failed logins for unknown emails cost the same as wrong passwords (BR-CUS-005).
_DUMMY_HASH = hash_password("timing-equaliser-Password1")


def _ensure_email_free(session: Session, email: str) -> None:
    if repository.get_by_email(session, email) is not None:
        raise ConflictError("Email is already registered", code="EMAIL_ALREADY_REGISTERED")  # BR-CUS-001


def register_customer(session: Session, request: RegisterRequest) -> Customer:
    email = normalize_email(request.email)
    ensure_strong_password(request.password)
    ensure_adult(request.date_of_birth, datetime.now(UTC).date())
    _ensure_email_free(session, email)
    customer = repository.add(
        session,
        Customer(
            email=email,
            password_hash=hash_password(request.password),
            full_name=request.full_name.strip(),
            phone=request.phone,
            date_of_birth=request.date_of_birth,
            address=request.address,
            role=Role.CUSTOMER.value,  # BR-CUS-004
        ),
    )
    logger.info("customer.registered", extra={"customer_id": customer.id, "email": email})
    return customer


def create_staff(session: Session, request: StaffCreateRequest) -> Customer:
    email = normalize_email(request.email)
    ensure_strong_password(request.password)
    _ensure_email_free(session, email)
    staff = repository.add(
        session,
        Customer(
            email=email,
            password_hash=hash_password(request.password),
            full_name=request.full_name.strip(),
            phone=request.phone,
            role=request.role,
        ),
    )
    logger.info("staff.created", extra={"customer_id": staff.id, "role": staff.role})
    return staff


def authenticate(session: Session, email: str, password: str, settings: Settings) -> tuple[str, int, str]:
    customer = repository.get_by_email(session, normalize_email(email))
    if customer is None:
        verify_password(password, _DUMMY_HASH)
        raise AuthenticationError("Invalid email or password", code="INVALID_CREDENTIALS")
    if not verify_password(password, customer.password_hash):
        logger.info("auth.login_failed", extra={"customer_id": customer.id})
        raise AuthenticationError("Invalid email or password", code="INVALID_CREDENTIALS")
    if not customer.is_active:
        raise ForbiddenError("Account is disabled", code="ACCOUNT_DISABLED")  # BR-CUS-006
    token, expires_in = create_access_token(
        subject=customer.id, email=customer.email, role=Role(customer.role), secret=settings.jwt_secret,
        issuer=settings.jwt_issuer, expires_minutes=settings.jwt_expires_minutes,
    )
    logger.info("auth.login_succeeded", extra={"customer_id": customer.id, "role": customer.role})
    return token, expires_in, customer.role


def get_customer(session: Session, customer_id: str) -> Customer:
    customer = repository.get_by_id(session, customer_id)
    if customer is None:
        raise NotFoundError("Customer not found", code="CUSTOMER_NOT_FOUND")
    return customer


def update_profile(session: Session, customer_id: str, request: ProfileUpdateRequest) -> Customer:
    customer = get_customer(session, customer_id)
    for field_name, value in request.model_dump(exclude_unset=True).items():
        setattr(customer, field_name, value.strip() if isinstance(value, str) else value)
    session.flush()
    logger.info("customer.profile_updated", extra={"customer_id": customer.id})
    return customer


def bootstrap_admin(session: Session, settings: Settings) -> None:
    # BR-CUS-009
    if not settings.bootstrap_admin_email or not settings.bootstrap_admin_password:
        return
    email = normalize_email(settings.bootstrap_admin_email)
    if repository.get_by_email(session, email) is not None:
        return
    ensure_strong_password(settings.bootstrap_admin_password)
    repository.add(
        session,
        Customer(
            email=email,
            password_hash=hash_password(settings.bootstrap_admin_password),
            full_name="Platform Administrator",
            phone="0000000000",
            role=Role.ADMIN.value,
        ),
    )
    logger.info("staff.bootstrap_admin_created", extra={"email": email})
