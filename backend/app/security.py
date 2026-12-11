"""Authentication, signed tokens, role checks and personal-data masking."""

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import Employee, User

ROLES = ("admin", "manager", "employee")

# ---------------------------------------------------------------- passwords


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000)
    return f"pbkdf2${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt, digest = stored.split("$")
    except ValueError:
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000)
    return hmac.compare_digest(candidate.hex(), digest)


# ---------------------------------------------------------------- tokens


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def create_token(user: User, sandbox_id: str | None = None) -> str:
    payload = {"uid": user.id, "role": user.role, "exp": int(time.time()) + settings.token_ttl_hours * 3600}
    if sandbox_id:
        payload["sandbox"] = sandbox_id
    return sign_payload(payload)


def sign_payload(payload: dict) -> str:
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    sig = _b64(hmac.new(settings.secret_key.encode(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def decode_token(token: str) -> dict | None:
    try:
        body, sig = token.split(".")
    except ValueError:
        return None
    expected = _b64(hmac.new(settings.secret_key.encode(), body.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        payload = json.loads(_unb64(body))
    except ValueError:
        return None
    if payload.get("exp", 0) < time.time():
        return None
    return payload


# ---------------------------------------------------------------- current user


@dataclass
class CurrentUser:
    user: User
    employee: Employee | None

    @property
    def id(self) -> int:
        return self.user.id

    @property
    def role(self) -> str:
        return self.user.role

    @property
    def name(self) -> str:
        return self.employee.full_name if self.employee else self.user.email

    @property
    def employee_id(self) -> int | None:
        return self.employee.id if self.employee else None


def get_current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> CurrentUser:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="auth.required")
    payload = decode_token(authorization.split(" ", 1)[1].strip())
    if not payload:
        raise HTTPException(status_code=401, detail="auth.invalid_token")
    if "uid" not in payload or payload.get("sandbox") != db.info.get("sandbox_id"):
        raise HTTPException(status_code=401, detail="auth.invalid_token")
    user = db.get(User, payload["uid"])
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="auth.inactive")
    employee = db.get(Employee, user.employee_id) if user.employee_id else None
    db.info["actor_name"] = employee.full_name if employee else user.email
    return CurrentUser(user=user, employee=employee)


def require_roles(*roles: str):
    def dependency(current: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if current.role not in roles:
            raise HTTPException(status_code=403, detail="auth.forbidden")
        return current

    return dependency


# ---------------------------------------------------------------- scope


def reports_chain(db: Session, employee: Employee) -> list[int]:
    """Ids of every manager above the employee, closest first."""
    chain: list[int] = []
    seen: set[int] = set()
    current = employee
    while current.manager_id and current.manager_id not in seen:
        chain.append(current.manager_id)
        seen.add(current.manager_id)
        nxt = db.get(Employee, current.manager_id)
        if not nxt:
            break
        current = nxt
    return chain


def manages(db: Session, current: CurrentUser, employee: Employee) -> bool:
    """A manager may decide for anyone below them in the reporting line, never for themselves."""
    if current.role != "manager" or not current.employee_id:
        return False
    if employee.id == current.employee_id:
        return False
    return current.employee_id in reports_chain(db, employee)


def can_view_employee(db: Session, current: CurrentUser, employee: Employee) -> bool:
    if current.role == "admin":
        return True
    if current.employee_id == employee.id:
        return True
    return manages(db, current, employee)


# ---------------------------------------------------------------- privacy


def mask_value(value: str | None, keep_end: int = 3) -> str | None:
    if not value:
        return value
    if keep_end <= 0 or len(value) <= keep_end:
        return "*" * len(value)
    return "*" * (len(value) - keep_end) + value[-keep_end:]


def mask_email(value: str | None) -> str | None:
    if not value or "@" not in value:
        return mask_value(value)
    local, domain = value.split("@", 1)
    return f"{local[0]}***@{domain}"
