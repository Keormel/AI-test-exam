"""Durable outbox, bounded retries, daily reminders and opt-in manager rules."""
import asyncio
import hashlib
import json
import logging
from datetime import date, datetime, time, timedelta

import httpx
from sqlalchemy import select, update

from ..activity import approver_user_ids, log_action, notify, user_for_employee, users_with_role
from ..config import settings
from ..database import SessionLocal
from ..models import (AutomationPolicy, AutomationReceipt, Document, IntegrationJob, LeaveRequest,
                      Process, Task, User, now)
from ..schemas import LeaveDecisionIn
from ..security import CurrentUser, manages
from . import connectors
from .leave import analyze_leave
from .workdays import count_working_days

log = logging.getLogger("relevo.automation")
_cycle_lock = asyncio.Lock()


def enqueue(db, key, operation, payload, *, process_id=None, task_id=None, leave_id=None, run_after=None):
    from ..config import seeding_context
    if seeding_context.get() or getattr(settings, "seeding", False):
        return None
    db.flush()
    existing = db.scalar(select(IntegrationJob).where(IntegrationJob.dedupe_key == key))
    if existing:
        return existing
    job = IntegrationJob(dedupe_key=key, operation=operation, payload_json=json.dumps(payload, ensure_ascii=False),
        process_id=process_id, task_id=task_id, leave_id=leave_id, run_after=run_after or now(), status="queued")
    db.add(job)
    db.flush()
    return job


def on_leave_change(db, req):
    if req.status not in ("approved", "cancelled"):
        return
    enqueue(db, f"leave:{req.id}:{req.start_date}:{req.end_date}:{req.status}", "calendar.sync", {
        "subject": "Absence: " + req.employee.full_name, "absence": True,
        "start": str(req.start_date), "end_exclusive": str(req.end_date + timedelta(days=1)),
        "cancelled": req.status == "cancelled"}, leave_id=req.id)


def on_hire_approved(db, p):
    e = p.employee
    enqueue(db, f"meeting:{p.id}", "calendar.sync", {"subject": "Welcome: " + e.full_name,
        "start": str(p.key_date), "end_exclusive": str(p.key_date), "start_time": "09:00:00", "end_time": "09:30:00",
        "attendees": [e.email] + ([e.manager.email] if e.manager else [])}, process_id=p.id)
    for task in p.tasks:
        if task.link_type == "access" and task.status == "todo":
            from ..models import SystemAccess
            access = db.get(SystemAccess, task.link_id)
            if access and access.system == "Relevo HR":
                from .processes import _apply_task_effect
                task.status, task.executor, task.completed_at, task.completed_by = "done", "auto", now(), "Relevo"
                _apply_task_effect(db, task, True)
            if access and access.system != "Relevo HR":
                enqueue(db, f"grant:{p.id}:{task.id}", "access.grant",
                    {"email": e.email, "name": e.full_name, "system": access.system}, process_id=p.id, task_id=task.id)
    for doc in p.documents:
        on_document_change(db, doc)


def on_document_change(db, doc):
    p = doc.process
    if doc.code == "welcome_email" and doc.status == "approved" and p.approved_at and p.status == "in_progress":
        # Approval is the trigger; sending an unreviewed AI draft is never implicit.
        content = doc.content or ""
        lines = content.splitlines()
        first = lines[0] if lines else "Welcome"
        subject = first.split(":", 1)[-1].strip()[:200]
        job = enqueue(db, f"welcome:{p.id}", "email.welcome", {"to": p.employee.personal_email,
            "subject": subject, "body": "\n".join(lines[1:]).strip(), "document_id": doc.id,
            "document_hash": hashlib.sha256(content.encode()).hexdigest()}, process_id=p.id)
        if job and job.status in ("queued", "blocked", "retry"):
            job.payload_json = json.dumps({"to": p.employee.personal_email, "subject": subject,
                "body": "\n".join(lines[1:]).strip(), "document_id": doc.id,
                "document_hash": hashlib.sha256(content.encode()).hexdigest()}, ensure_ascii=False)
            job.status, job.run_after, job.last_error = "queued", now(), None


def on_hire_cancelled(db, p):
    if not p.approved_at:
        return
    enqueue(db, f"cancel-hire:disable:{p.id}", "identity.disable", {"email": p.employee.email, "cleanup": True}, process_id=p.id)
    from ..models import SystemAccess
    for access in db.scalars(select(SystemAccess).where(SystemAccess.employee_id == p.employee_id, SystemAccess.status == "active")):
        if access.system == "Relevo HR":
            access.status, access.revoked_at = "revoked", date.today()
            continue
        enqueue(db, f"cancel-hire:revoke:{p.id}:{access.id}", "access.revoke", {"email": p.employee.email,
            "name": p.employee.full_name, "system": access.system, "cleanup": True, "cleanup_access_id": access.id}, process_id=p.id)
    meeting = db.scalar(select(IntegrationJob).where(IntegrationJob.dedupe_key == f"meeting:{p.id}"))
    if meeting and meeting.external_id:
        payload = json.loads(meeting.payload_json)
        payload.update(cancelled=True, cleanup=True)
        cleanup = enqueue(db, f"cancel-hire:meeting:{p.id}", "calendar.sync", payload, process_id=p.id)
        if cleanup:
            cleanup.external_id = meeting.external_id


def on_departure_authorized(db, p):
    if not p.approved_by_id:
        return
    enqueue(db, f"disable:{p.id}", "identity.disable", {"email": p.employee.email}, process_id=p.id,
            run_after=datetime.combine(p.key_date, time(18)))
    from ..models import SystemAccess
    for task in p.tasks:
        if task.link_type == "access":
            access = db.get(SystemAccess, task.link_id)
            if access and access.system == "Relevo HR":
                enqueue(db, f"local-disable:{p.id}", "local.account.disable", {"employee_id": p.employee_id},
                    process_id=p.id, task_id=task.id, run_after=datetime.combine(p.key_date, time(18)))
            if access and access.system != "Relevo HR":
                enqueue(db, f"revoke:{p.id}:{task.id}", "access.revoke", {
                    "email": p.employee.email, "name": p.employee.full_name, "system": access.system},
                    process_id=p.id, task_id=task.id, run_after=datetime.combine(p.key_date, time(18)))


def auto_approve(db):
    from .leave_flow import decide
    # Recalculate sequentially; each decision is visible to the following request.
    for req in db.scalars(select(LeaveRequest).where(LeaveRequest.status == "pending").order_by(LeaveRequest.id)).all():
        emp = req.employee
        if req.leave_type != "annual" or emp.status != "active" or req.start_date < date.today() or req.start_date.year != req.end_date.year:
            continue
        manager = db.scalar(select(User).where(User.employee_id == emp.manager_id, User.role == "manager", User.is_active.is_(True)))
        policy = db.get(AutomationPolicy, manager.id) if manager else None
        if not policy or not policy.enabled:
            continue
        actor = CurrentUser(manager, manager.employee)
        if not manages(db, actor, emp):
            continue
        analysis = analyze_leave(db, emp, req.leave_type, req.start_date, req.end_date, exclude_request_id=req.id)
        notice = count_working_days(date.today() + timedelta(days=1), req.start_date - timedelta(days=1))
        if analysis["recommendation"] != "approve" or analysis["working_days"] > policy.max_days or notice < policy.min_notice_days:
            continue
        decide(db, actor, req.id, LeaveDecisionIn(decision="approve", comment="Auto-approved under the direct manager's configured policy."))
        log_action(db, None, "leave.auto_approved", "leave", req.id, policy_manager=manager.id)
        notify(db, [manager.id], ("Concediu aprobat automat", "Leave automatically approved", "Отпуск согласован автоматически"),
               (emp.full_name, emp.full_name, emp.full_name), "/leave?tab=approvals")
        db.flush()


def remind(db):
    today = date.today()
    for task in db.scalars(select(Task).join(Process).where(Task.status == "todo", Task.executor == "human",
            Task.due_date < today, Process.status.in_(("in_progress", "awaiting_confirmation")))).all():
        key = f"reminder:{task.id}:{today}"
        if db.get(AutomationReceipt, key):
            continue
        db.add(AutomationReceipt(key=key))
        recipients = set(approver_user_ids(db, task.process.employee))
        owner = user_for_employee(db, task.assignee_employee_id)
        recipients.update([owner] if owner else users_with_role(db, "admin"))
        titles = ("Sarcină întârziată", "Overdue task", "Просроченная задача")
        body = (task.title_ro, task.title_en, task.title_ru)
        notify(db, recipients, titles, body, f"/{task.process.kind}/{task.process_id}")
        log_action(db, None, "automation.reminder", "task", task.id)


def guard(db, job):
    payload = json.loads(job.payload_json)
    if job.process_id:
        p = db.get(Process, job.process_id)
        cleanup = payload.get("cleanup") and job.operation in ("access.revoke", "identity.disable", "calendar.sync")
        if not p or (not cleanup and (p.status == "cancelled" or (p.kind == "onboarding" and p.employee.status in ("offboarding", "archived")))):
            return None
        if job.operation == "access.grant" and (not p.approved_at or p.status not in ("in_progress", "completed")):
            return None
        if job.operation in ("access.revoke", "identity.disable", "local.account.disable") and not p.approved_at:
            raise connectors.Blocked("departure.manager_authorization_required")
        if job.operation == "email.welcome":
            doc = db.get(Document, payload["document_id"])
            if not doc or doc.status != "approved" or hashlib.sha256((doc.content or "").encode()).hexdigest() != payload["document_hash"]:
                raise connectors.Blocked("document.changed_reapproval_required")
        if job.operation == "esign.request":
            doc = db.get(Document, payload["document_id"])
            if not doc or doc.status != "approved" or doc.content != payload["content"]:
                raise connectors.Blocked("document.changed_reapproval_required")
    if job.leave_id:
        req = db.get(LeaveRequest, job.leave_id)
        stale = not req or payload["start"] != str(req.start_date) or payload["end_exclusive"] != str(req.end_date + timedelta(days=1)) or payload["cancelled"] != (req.status == "cancelled")
        if stale and not (job.attempts > 0 and not job.external_id):
            return None
        if not req:
            return None
        previous = db.scalar(select(IntegrationJob).where(IntegrationJob.leave_id == req.id,
            IntegrationJob.id != job.id, IntegrationJob.external_id.is_not(None)).order_by(IntegrationJob.id.desc()))
        if previous:
            job.external_id = previous.external_id
    return payload


async def run_cycle():
    if _cycle_lock.locked():
        return {"busy": True}
    async with _cycle_lock:
        with SessionLocal() as db:
            auto_approve(db)
            remind(db)
            # Crash recovery: writes with idempotency may retry; SMTP needs reconciliation.
            for job in db.scalars(select(IntegrationJob).where(IntegrationJob.status == "running", IntegrationJob.lease_until < now())):
                job.status = "needs_review" if job.operation.startswith("email.") else "queued"
                job.last_error = "connector.interrupted"
            db.commit()
            ids = list(db.scalars(select(IntegrationJob.id).where(IntegrationJob.status.in_(("queued", "retry", "awaiting")),
                IntegrationJob.run_after <= now()).order_by(IntegrationJob.id).limit(30)))
        for job_id in ids:
            await run_job(job_id)
        return {"processed": len(ids)}


async def run_job(job_id):
    with SessionLocal() as db:
        claimed = db.execute(update(IntegrationJob).where(IntegrationJob.id == job_id,
            IntegrationJob.status.in_(("queued", "retry", "awaiting")), IntegrationJob.run_after <= now())
            .values(status="running", lease_until=now() + timedelta(minutes=5)))
        if claimed.rowcount != 1:
            db.rollback()
            return
        db.commit()
        job = db.get(IntegrationJob, job_id)
        def save_receipt(external_id):
            job.external_id = str(external_id)
            db.commit()
        job.save_receipt = save_receipt
        try:
            payload = guard(db, job)
            if payload is None:
                job.status = "cancelled"
                db.commit()
                return
            db.commit()
            if job.operation == "local.account.disable":
                account = db.scalar(select(User).where(User.employee_id == payload["employee_id"]))
                if account:
                    account.is_active = False
                result = {"verified": True, "state": "app_account_disabled"}
            else:
                result = await connectors.dispatch(job, payload)
            if not result.get("verified"):
                raise RuntimeError("connector.verification_failed")
            job.status, job.result_json = "succeeded", json.dumps(result)
            job.external_id = result.get("external_id")
            job.last_error = None
            if payload.get("cleanup_access_id"):
                from ..models import SystemAccess
                access = db.get(SystemAccess, payload["cleanup_access_id"])
                if access:
                    access.status, access.revoked_at = "revoked", date.today()
            if job.task_id:
                task = db.get(Task, job.task_id)
                if task and task.status == "todo" and task.process.status not in ("cancelled", "completed"):
                    from .processes import _apply_task_effect, _update_process_state
                    task.status, task.completed_at, task.completed_by, task.executor = "done", now(), "Relevo (verified integration)", "auto"
                    _apply_task_effect(db, task, True)
                    owner = db.get(User, task.process.approved_by_id or task.process.created_by_id)
                    if owner:
                        _update_process_state(db, CurrentUser(owner, owner.employee), task.process)
            if job.operation == "esign.request" and job.process_id:
                p = db.get(Process, job.process_id)
                recipients = set(approver_user_ids(db, p.employee)) | set(users_with_role(db, "admin"))
                if uid := user_for_employee(db, p.employee_id):
                    recipients.add(uid)
                notify(db, recipients, ("Document semnat", "Document signed", "Документ подписан"),
                    (payload.get("title"), payload.get("title"), payload.get("title")), f"/{p.kind}/{p.id}")
            log_action(db, None, "integration.succeeded", "job", job.id, operation=job.operation, external_id=job.external_id)
        except connectors.Awaiting as exc:
            job.status, job.external_id = "awaiting", exc.external_id
            job.run_after = now() + timedelta(minutes=5)
        except connectors.Blocked as exc:
            job.status, job.last_error = "blocked", str(exc)
        except connectors.Uncertain:
            job.status, job.last_error = "needs_review", "connector.mail_delivery_uncertain"
        except Exception as exc:
            job.attempts += 1
            status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
            job.last_error = f"connector.http_{status}" if status else "connector.delivery_failed"
            job.status = "failed" if job.attempts >= 5 or (status and 400 <= status < 500 and status not in (408, 409, 429)) else "retry"
            job.run_after = now() + timedelta(seconds=min(3600, 30 * 2 ** job.attempts))
        if job.status in ("failed", "blocked", "needs_review"):
            log_action(db, None, "integration.attention", "job", job.id, error=job.last_error)
            expected_configuration = job.last_error in {"connector.external_disabled", "connector.smtp_not_configured",
                "connector.graph_not_configured", "connector.calendar_not_configured", "connector.graph_domain_not_configured",
                "connector.esign_not_configured", "connector.system_not_mapped"}
            if not expected_configuration:
                notify(db, users_with_role(db, "admin"), ("Integrarea necesită atenție", "Integration needs attention", "Интеграция требует внимания"),
                       (job.operation, job.operation, job.operation), "/settings", send_email=False)
        job.updated_at, job.lease_until = now(), None
        db.commit()


async def worker():
    while True:
        try:
            await run_cycle()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.warning("Automation cycle failed; will retry on the next tick")
        await asyncio.sleep(settings.worker_interval)
