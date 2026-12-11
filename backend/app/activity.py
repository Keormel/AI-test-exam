"""Audit trail and in-app notifications."""

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import AuditLog, Employee, Notification, User
from .security import CurrentUser, reports_chain


def log_action(
    db: Session,
    actor: CurrentUser | None,
    action: str,
    entity_type: str | None = None,
    entity_id: int | None = None,
    **details,
) -> None:
    db.add(
        AuditLog(
            user_id=actor.id if actor else None,
            actor_name=actor.name if actor else "Relevo",
            actor_role=actor.role if actor else "system",
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details_json=json.dumps(details, ensure_ascii=False, default=str),
        )
    )


def notify(
    db: Session,
    user_ids: set[int] | list[int],
    title: tuple[str, str, str],
    body: tuple[str, str, str] | None = None,
    link: str | None = None,
    skip_user_id: int | None = None,
    send_email: bool = True,
) -> None:
    """Title and body are (ro, en, ru) triples, so every reader gets the text in their interface language."""
    b_ro, b_en, b_ru = body or (None, None, None)
    for uid in set(user_ids):
        if uid == skip_user_id:
            continue
        notification = Notification(user_id=uid, title_ro=title[0], title_en=title[1], title_ru=title[2],
                                    body_ro=b_ro, body_en=b_en, body_ru=b_ru, link=link)
        db.add(notification)
        from .config import settings
        if send_email and not getattr(settings, "seeding", False):
            db.flush()
            recipient = db.get(User, uid)
            if recipient and recipient.is_active:
                from .services.automation import enqueue
                enqueue(db, f"notification:{notification.id}", "email.notification", {
                    "to": recipient.email, "subject": title[0], "body": (b_ro or "") + ("\n" + link if link else "")})


def users_with_role(db: Session, role: str) -> list[int]:
    return list(db.scalars(select(User.id).where(User.role == role, User.is_active.is_(True))))


def user_for_employee(db: Session, employee_id: int | None) -> int | None:
    if not employee_id:
        return None
    return db.scalar(select(User.id).where(User.employee_id == employee_id, User.is_active.is_(True)))


def approver_user_ids(db: Session, employee: Employee) -> list[int]:
    """Manager accounts that sit above the employee in the reporting line."""
    chain = reports_chain(db, employee)
    if not chain:
        return []
    rows = db.scalars(
        select(User.id).where(User.employee_id.in_(chain), User.role == "manager", User.is_active.is_(True))
    )
    return list(rows)
