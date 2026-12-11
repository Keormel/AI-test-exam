from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..activity import log_action
from ..ai import generators as gen
from ..ai.llm import ai_status
from ..config import settings
from ..database import get_db
from ..models import AuditLog, Department, Employee, LeaveRequest, Notification, Policy, Process, Task
from ..security import CurrentUser, can_view_employee, get_current_user, require_roles
from ..serializers import (audit_out, employee_brief, employee_full, leave_out, notification_out, process_summary,
                           task_out)
from ..services.insights import build_insights, dashboard_stats, recent_activity
from ..services.leave import leave_balance

router = APIRouter(prefix="/api", tags=["core"])
Lang = Literal["ro", "en", "ru"]


@router.get("/meta")
def meta(db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    departments = db.scalars(select(Department).order_by(Department.id)).all()
    people = db.scalars(select(Employee).where(Employee.status.in_(("active", "onboarding", "offboarding")))
                        .order_by(Employee.last_name)).all()
    return {
        "today": date.today().isoformat(),
        "ai": ai_status(),
        "demo_mode": settings.demo_mode,
        "departments": [{"id": d.id, "code": d.code, "name_ro": d.name_ro, "name_en": d.name_en, "name_ru": d.name_ru,
                         "min_coverage": d.min_coverage} for d in departments],
        "people": [{"id": e.id, "name": e.full_name, "position": e.position, "department_id": e.department_id,
                    "status": e.status} for e in people],
    }


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    if current.role == "employee":
        emp = current.employee
        if not emp:
            raise HTTPException(404, "employee.not_found")
        my_tasks = db.scalars(select(Task).join(Process).where(
            Task.assignee_employee_id == emp.id, Task.status == "todo",
            Process.status.in_(("in_progress", "awaiting_confirmation"))).order_by(Task.due_date)).all()
        requests = db.scalars(select(LeaveRequest).where(LeaveRequest.employee_id == emp.id)
                              .order_by(LeaveRequest.start_date.desc()).limit(6)).all()
        today = date.today()
        team_away = db.scalars(select(LeaveRequest).join(Employee).where(
            Employee.department_id == emp.department_id, LeaveRequest.status == "approved",
            LeaveRequest.end_date >= today, LeaveRequest.start_date <= today + timedelta(days=30),
            Employee.status != "archived").order_by(LeaveRequest.start_date)).all()
        return {
            "view": "employee",
            "balance": leave_balance(db, emp, today.year),
            "my_tasks": [task_out(db, t, current) | {"process_id": t.process_id, "process_kind": t.process.kind,
                                                     "process_employee": t.process.employee.full_name} for t in my_tasks],
            "my_requests": [leave_out(db, r, current) for r in requests],
            "team_away": [leave_out(db, r, current) for r in team_away],
            "activity": [audit_out(a) for a in recent_activity(db, 8, user_id=current.id)],
        }
    return {
        "view": "manager",
        **dashboard_stats(db),
        "insights": build_insights(db),
        "activity": [audit_out(a) for a in recent_activity(db, 12)],
    }


@router.post("/dashboard/brief")
async def dashboard_brief(lang: Lang = "ro", db: Session = Depends(get_db),
                          current: CurrentUser = Depends(require_roles("admin", "manager"))):
    insights = build_insights(db)
    result = await gen.dashboard_brief(insights, lang)
    log_action(db, current, "ai.brief_generated", None, None, mode=result.mode)
    db.commit()
    return {"text": result.text, "mode": result.mode, "error": result.error, "insights_used": len(insights)}


# ------------------------------------------------------------------ employees


@router.get("/employees")
def list_employees(
    q: str | None = Query(default=None, max_length=80),
    department_id: int | None = None,
    status: str | None = Query(default=None, pattern="^(active|onboarding|offboarding|archived|current|all)$"),
    db: Session = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
):
    query = select(Employee).order_by(Employee.last_name, Employee.first_name)
    if current.role == "employee":
        status = "current"  # employees see the directory of current colleagues only
    if status in (None, "current"):
        query = query.where(Employee.status != "archived")
    elif status != "all":
        query = query.where(Employee.status == status)
    if department_id:
        query = query.where(Employee.department_id == department_id)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(or_(Employee.first_name.ilike(like), Employee.last_name.ilike(like),
                                Employee.position.ilike(like), Employee.email.ilike(like)))
    rows = db.scalars(query).all()
    year = date.today().year
    out = []
    for e in rows:
        item = employee_brief(e)
        if current.role != "employee" or e.id == current.employee_id:
            item["leave_available"] = leave_balance(db, e, year)["available"] if e.status != "archived" else None
        item["can_view"] = can_view_employee(db, current, e)
        out.append(item)
    return out


@router.get("/employees/{employee_id}")
def get_employee(employee_id: int, db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    e = db.get(Employee, employee_id)
    if not e:
        raise HTTPException(404, "employee.not_found")
    if not can_view_employee(db, current, e):
        raise HTTPException(403, "auth.forbidden")
    return employee_full(db, e, current)


@router.post("/employees/{employee_id}/reveal")
def reveal_personal_data(employee_id: int, db: Session = Depends(get_db),
                         current: CurrentUser = Depends(require_roles("admin"))):
    """Unmasked personal data, admin only. Every access is written to the audit log."""
    e = db.get(Employee, employee_id)
    if not e:
        raise HTTPException(404, "employee.not_found")
    log_action(db, current, "personal_data.viewed", "employee", e.id, employee=e.full_name)
    db.commit()
    return {"personal_email": e.personal_email, "phone": e.phone, "personal_id": e.personal_id, "address": e.address,
            "birth_date": e.birth_date.isoformat() if e.birth_date else None}


# ------------------------------------------------------------------ notifications


@router.get("/notifications")
def notifications(db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    rows = db.scalars(select(Notification).where(Notification.user_id == current.id)
                      .order_by(Notification.id.desc()).limit(30)).all()
    unread = db.scalar(select(func.count()).select_from(Notification).where(
        Notification.user_id == current.id, Notification.is_read.is_(False)))
    return {"unread": unread, "items": [notification_out(n) for n in rows]}


@router.post("/notifications/{notification_id}/read")
def read_notification(notification_id: int, db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    n = db.get(Notification, notification_id)
    if not n or n.user_id != current.id:
        raise HTTPException(404, "notification.not_found")
    n.is_read = True
    db.commit()
    return {"ok": True}


@router.post("/notifications/read-all")
def read_all(db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    for n in db.scalars(select(Notification).where(Notification.user_id == current.id, Notification.is_read.is_(False))):
        n.is_read = True
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ audit


@router.get("/audit")
def audit(
    q: str | None = Query(default=None, max_length=80),
    action: str | None = Query(default=None, max_length=40),
    role: str | None = Query(default=None, pattern="^(admin|manager|employee|system)$"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current: CurrentUser = Depends(require_roles("admin")),
):
    query = select(AuditLog)
    if action:
        query = query.where(AuditLog.action.like(f"{action}%"))
    if role:
        query = query.where(AuditLog.actor_role == role)
    if q:
        like = f"%{q}%"
        query = query.where(or_(AuditLog.actor_name.ilike(like), AuditLog.details_json.ilike(like)))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(AuditLog.id.desc()).limit(limit).offset(offset)).all()
    return {"total": total, "items": [audit_out(a) for a in rows]}


# ------------------------------------------------------------------ policies & system


@router.get("/policies")
def policies(db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    return [{"code": p.code, "title_ro": p.title_ro, "title_en": p.title_en, "title_ru": p.title_ru, "content_ro": p.content_ro,
             "content_en": p.content_en, "content_ru": p.content_ru} for p in db.scalars(select(Policy).order_by(Policy.id))]


@router.post("/system/reset-demo")
async def reset_demo(db: Session = Depends(get_db), current: CurrentUser = Depends(require_roles("admin"))):
    if not settings.demo_mode:
        raise HTTPException(403, "auth.demo_disabled")
    from ..seed import reset_and_seed
    from ..services.automation import _cycle_lock
    if db.info.get("sandbox_id"):
        from sqlalchemy.orm import sessionmaker
        bound = db.get_bind()
        db.close()
        reset_and_seed(bound, sessionmaker(bind=bound, expire_on_commit=False))
        return {"ok": True}
    async with _cycle_lock:
        reset_and_seed()
    return {"ok": True}


@router.get("/processes")
def list_processes(kind: Literal["onboarding", "offboarding"], db: Session = Depends(get_db),
                   current: CurrentUser = Depends(get_current_user)):
    rows = db.scalars(select(Process).where(Process.kind == kind).order_by(Process.created_at.desc())).all()
    visible = [p for p in rows if current.role == "admin" or can_view_employee(db, current, p.employee)]
    return [process_summary(p) for p in visible]
