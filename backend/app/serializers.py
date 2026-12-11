"""Turn ORM objects into JSON-ready dicts, applying privacy rules for the viewer."""

from datetime import date
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from .ai.generators import leave_explanation_template
from .models import AuditLog, Employee, Equipment, IntegrationJob, LeaveRequest, Notification, Process, SystemAccess, Task
from .security import CurrentUser, can_view_employee, manages, mask_email, mask_value
from .services.leave import leave_balance
from .services.processes import can_complete_task, localized_ai_texts, process_progress

SENSITIVE_LEAVE = {"sick", "parental"}


def iso(value) -> str | None:
    return value.isoformat() if value else None


def employee_brief(e: Employee) -> dict:
    return {
        "id": e.id, "name": e.full_name, "first_name": e.first_name, "last_name": e.last_name,
        "position": e.position, "email": e.email, "status": e.status, "avatar_hue": e.avatar_hue,
        "department_id": e.department_id,
        "department": {"id": e.department.id, "code": e.department.code, "name_ro": e.department.name_ro, "name_en": e.department.name_en,
                       "name_ru": e.department.name_ru},
        "manager_id": e.manager_id, "manager_name": e.manager.full_name if e.manager else None,
        "hire_date": iso(e.hire_date), "end_date": iso(e.end_date), "work_mode": e.work_mode,
    }


def employee_full(db: Session, e: Employee, viewer: CurrentUser) -> dict:
    data = employee_brief(e)
    is_self = viewer.employee_id == e.id
    data["personal"] = {
        "personal_email": e.personal_email if is_self else mask_email(e.personal_email),
        "phone": e.phone if is_self else mask_value(e.phone, 3),
        "personal_id": e.personal_id if is_self else mask_value(e.personal_id, 0) if e.personal_id else None,
        "address": e.address if is_self else ("***" if e.address else None),
        "birth_date": iso(e.birth_date) if is_self or viewer.role == "admin" else None,
        "masked": not is_self,
        "can_reveal": viewer.role == "admin" and not is_self,
    }
    year = date.today().year
    data.update({
        "contract_type": e.contract_type, "annual_leave_days": e.annual_leave_days, "track": e.track,
        "responsibilities": e.responsibilities,
        "balance": leave_balance(db, e, year),
        "equipment": [{"id": x.id, "kind": x.kind, "name": x.name, "serial": x.serial, "status": x.status,
                       "assigned_at": iso(x.assigned_at), "returned_at": iso(x.returned_at)}
                      for x in db.scalars(select(Equipment).where(Equipment.employee_id == e.id))],
        "access": [{"id": a.id, "system": a.system, "status": a.status, "granted_at": iso(a.granted_at), "revoked_at": iso(a.revoked_at)}
                   for a in db.scalars(select(SystemAccess).where(SystemAccess.employee_id == e.id))],
        "processes": [process_summary(p) for p in db.scalars(select(Process).where(Process.employee_id == e.id).order_by(Process.id))],
        "leave_requests": [leave_out(db, r, viewer) for r in db.scalars(
            select(LeaveRequest).where(LeaveRequest.employee_id == e.id).order_by(LeaveRequest.start_date.desc()))],
        "reports": [employee_brief(r) for r in db.scalars(select(Employee).where(Employee.manager_id == e.id, Employee.status != "archived"))],
    })
    return data


def leave_type_for(db: Session, r: LeaveRequest, viewer: CurrentUser) -> str:
    if r.leave_type in SENSITIVE_LEAVE and viewer.role != "admin" and not can_view_employee(db, viewer, r.employee):
        return "absence"
    return r.leave_type


def leave_out(db: Session, r: LeaveRequest, viewer: CurrentUser, analysis: dict | None = None, lang: str | None = None) -> dict:
    visible_type = leave_type_for(db, r, viewer)
    out = {
        "id": r.id, "employee": employee_brief(r.employee), "leave_type": visible_type,
        "start_date": iso(r.start_date), "end_date": iso(r.end_date), "working_days": r.working_days,
        "comment": r.comment if visible_type != "absence" else None, "status": r.status, "created_at": iso(r.created_at),
        "decided_at": iso(r.decided_at), "decision_comment": r.decision_comment,
        "decided_by": (r.decided_by.employee.full_name if r.decided_by and r.decided_by.employee else None),
    }
    if analysis is not None:
        out["analysis"] = analysis
        out["ai_explanation"] = r.ai_explanation
        out["ai_mode"] = r.ai_mode
        if r.ai_mode == "demo" and lang:
            # Template text is rebuilt in the viewer's language; live AI text stays as written (regenerate to translate).
            out["ai_explanation"] = leave_explanation_template(analysis, lang)
    return out


def process_summary(p: Process) -> dict:
    return {
        "id": p.id, "kind": p.kind, "status": p.status, "key_date": iso(p.key_date), "reason": p.reason,
        "employee": employee_brief(p.employee), "created_at": iso(p.created_at), "approved_at": iso(p.approved_at),
        "completed_at": iso(p.completed_at), "progress": process_progress(p), "ai_mode": p.ai_mode,
    }


def task_out(db: Session, t: Task, viewer: CurrentUser) -> dict:
    return {
        "id": t.id, "phase": t.phase, "title_ro": t.title_ro, "title_en": t.title_en, "title_ru": t.title_ru, "detail": t.detail,
        "executor": t.executor, "assignee_type": t.assignee_type,
        "assignee": {"id": t.assignee.id, "name": t.assignee.full_name} if t.assignee else None,
        "status": t.status, "due_date": iso(t.due_date), "completed_at": iso(t.completed_at), "completed_by": t.completed_by,
        "link_type": t.link_type, "can_complete": can_complete_task(db, viewer, t),
        "overdue": t.status == "todo" and bool(t.due_date and t.due_date < date.today()),
    }


def process_full(db: Session, p: Process, viewer: CurrentUser, lang: str | None = None) -> dict:
    data = process_summary(p)
    data.update({
        "notes": p.notes, "ai_plan": p.ai_plan, "welcome_email": p.welcome_email, "exit_questions": p.exit_questions,
        "unused_leave_days": p.unused_leave_days,
        "buddy": employee_brief(p.buddy) if p.buddy else None,
        "handover_to": employee_brief(p.handover_to) if p.handover_to else None,
        "personal_email": p.employee.personal_email if viewer.role in ("admin", "manager") else None,
        # The manager in the reporting chain confirms hires and closes offboarding. Admin and managers edit documents.
        "can_manage": viewer.role == "manager" and manages(db, viewer, p.employee),
        "can_edit_documents": viewer.role == "admin" or (viewer.role == "manager" and manages(db, viewer, p.employee)),
        "tasks": [task_out(db, t, viewer) for t in p.tasks],
        "documents": [{"id": d.id, "kind": d.kind, "code": d.code, "title_ro": d.title_ro, "title_en": d.title_en, "title_ru": d.title_ru,
                       "status": d.status, "content": d.content, "generated_by": d.generated_by, "updated_at": iso(d.updated_at)}
                      for d in p.documents],
    })
    if lang:
        data.update(localized_ai_texts(p, lang))
    if can_view_employee(db, viewer, p.employee):
        signatures = {}
        for job in db.scalars(select(IntegrationJob).where(IntegrationJob.process_id == p.id,
                IntegrationJob.operation == "esign.request").order_by(IntegrationJob.id)):
            payload = json.loads(job.payload_json)
            signatures[payload.get("document_id")] = (job, payload)
        for doc in data["documents"]:
            if doc["id"] in signatures:
                job, payload = signatures[doc["id"]]
                doc["signature"] = {"status": job.status if payload.get("content") == doc["content"] else "superseded",
                    "external_id": job.external_id, "updated_at": iso(job.updated_at), "job_id": job.id}
    return data


def audit_out(a: AuditLog) -> dict:
    return {"id": a.id, "created_at": iso(a.created_at), "actor_name": a.actor_name, "actor_role": a.actor_role,
            "action": a.action, "entity_type": a.entity_type, "entity_id": a.entity_id, "details": a.details}


def notification_out(n: Notification) -> dict:
    return {"id": n.id, "title_ro": n.title_ro, "title_en": n.title_en, "title_ru": n.title_ru,
            "body_ro": n.body_ro, "body_en": n.body_en, "body_ru": n.body_ru,
            "link": n.link, "is_read": n.is_read, "created_at": iso(n.created_at)}
