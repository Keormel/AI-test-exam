from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..activity import log_action
from ..config import settings
from ..database import get_db
from ..models import Employee, User, now
from ..schemas import DemoLoginIn, LoginIn
from ..security import CurrentUser, create_token, get_current_user, verify_password
from ..serializers import employee_brief

router = APIRouter(prefix="/api/auth", tags=["auth"])

DEMO_ACCOUNTS = {
    "admin": "admin@nordvia.demo",
    "manager": "manager@nordvia.demo",
    "employee": "angajat@nordvia.demo",
}
DEMO_PASSWORD = "demo1234"


def session_payload(db: Session, user: User) -> dict:
    emp = db.get(Employee, user.employee_id) if user.employee_id else None
    return {
        "token": create_token(user, db.info.get("sandbox_id")),
        "user": {"id": user.id, "email": user.email, "role": user.role, "employee": employee_brief(emp) if emp else None},
    }


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="auth.bad_credentials")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="auth.inactive")
    user.last_login = now()
    actor = CurrentUser(user=user, employee=db.get(Employee, user.employee_id) if user.employee_id else None)
    log_action(db, actor, "auth.login", "user", user.id)
    db.commit()
    return session_payload(db, user)


@router.get("/demo-accounts")
def demo_accounts(db: Session = Depends(get_db)):
    if not settings.demo_mode:
        return {"enabled": False, "accounts": []}
    out = []
    for role, email in DEMO_ACCOUNTS.items():
        user = db.scalar(select(User).where(User.email == email))
        if user:
            emp = db.get(Employee, user.employee_id) if user.employee_id else None
            out.append({"role": role, "email": email, "password": DEMO_PASSWORD,
                        "name": emp.full_name if emp else email, "position": emp.position if emp else None})
    return {"enabled": True, "accounts": out}


@router.post("/demo-login")
def demo_login(body: DemoLoginIn, db: Session = Depends(get_db)):
    """Quick role switch for presentations. Disabled when DEMO_MODE=false."""
    if not settings.demo_mode:
        raise HTTPException(status_code=403, detail="auth.demo_disabled")
    user = db.scalar(select(User).where(User.email == DEMO_ACCOUNTS[body.role]))
    if not user or not user.is_active:
        raise HTTPException(status_code=404, detail="auth.demo_missing")
    user.last_login = now()
    actor = CurrentUser(user=user, employee=db.get(Employee, user.employee_id) if user.employee_id else None)
    log_action(db, actor, "auth.role_switch", "user", user.id, role=body.role)
    db.commit()
    return session_payload(db, user)


@router.get("/me")
def me(current: CurrentUser = Depends(get_current_user)):
    return {"id": current.id, "email": current.user.email, "role": current.role,
            "employee": employee_brief(current.employee) if current.employee else None}
