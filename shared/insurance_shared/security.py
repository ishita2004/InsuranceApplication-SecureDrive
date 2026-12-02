"""JWT issuing/verification, password hashing and RBAC dependencies (SEC-01 … SEC-04)."""

import base64
import hashlib
import hmac
import os
import re
import secrets
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from insurance_shared.errors import AuthenticationError, ForbiddenError

# SEC-02. Overridable only to speed up test suites; production uses the default.
PBKDF2_ITERATIONS = int(os.environ.get("PASSWORD_HASH_ITERATIONS", "390000"))
_ALGORITHM = "HS256"
_PASSWORD_RE = re.compile(r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d).{10,128}$")


class Role(StrEnum):
    CUSTOMER = "CUSTOMER"
    ADJUSTER = "ADJUSTER"
    ADMIN = "ADMIN"


STAFF_ROLES = frozenset({Role.ADJUSTER, Role.ADMIN})


@dataclass(frozen=True)
class Principal:
    id: str
    email: str
    role: Role
    token: str = ""

    @property
    def is_staff(self) -> bool:
        return self.role in STAFF_ROLES


# --- passwords (SEC-02, SEC-03) -------------------------------------------------

def is_strong_password(password: str) -> bool:
    return bool(_PASSWORD_RE.match(password))


def hash_password(password: str, iterations: int | None = None) -> str:
    iterations = iterations or PBKDF2_ITERATIONS
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return f"pbkdf2_sha256${iterations}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt_b64, digest_b64 = encoded.split("$")
    except ValueError:
        return False
    if algorithm != "pbkdf2_sha256":
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt_b64), int(iterations))
    return hmac.compare_digest(digest, base64.b64decode(digest_b64))


# --- JWT (SEC-01) ---------------------------------------------------------------

def create_access_token(
    *, subject: str, email: str, role: Role, secret: str, issuer: str, expires_minutes: int
) -> tuple[str, int]:
    now = datetime.now(UTC)
    expires_in = expires_minutes * 60
    claims = {
        "sub": subject,
        "email": email,
        "role": str(role),
        "iss": issuer,
        "iat": now,
        "exp": now + timedelta(seconds=expires_in),
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(claims, secret, algorithm=_ALGORITHM), expires_in


def decode_access_token(token: str, *, secret: str, issuer: str) -> Principal:
    try:
        claims = jwt.decode(
            token, secret, algorithms=[_ALGORITHM], issuer=issuer,
            options={"require": ["sub", "role", "exp", "iss"]},
        )
        role = Role(claims["role"])
    except (jwt.PyJWTError, ValueError) as exc:
        raise AuthenticationError("Invalid or expired token") from exc
    return Principal(id=claims["sub"], email=claims.get("email", ""), role=role, token=token)


# --- FastAPI dependencies (SEC-04) ------------------------------------------------

_bearer = HTTPBearer(auto_error=False)


def get_current_principal(
    request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)
) -> Principal:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Missing bearer token")
    settings = request.app.state.settings
    return decode_access_token(credentials.credentials, secret=settings.jwt_secret, issuer=settings.jwt_issuer)


def require_roles(*roles: Role) -> Callable[..., Principal]:
    allowed = frozenset(roles)

    def dependency(principal: Principal = Depends(get_current_principal)) -> Principal:
        if principal.role not in allowed:
            raise ForbiddenError("Insufficient role for this operation")
        return principal

    return dependency
