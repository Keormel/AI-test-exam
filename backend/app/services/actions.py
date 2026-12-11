"""Server-owned, expiring action previews. The model can prepare, never execute."""
import json
import hashlib
import uuid
from datetime import timedelta

from fastapi import HTTPException
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select, update

from ..activity import log_action
from ..models import ActionProposal, Department, Document, Employee, LeaveRequest, Process, now
from ..schemas import LeaveCreateIn, LeaveDecisionIn, OffboardingIn, OnboardingIn
from ..security import manages
from .leave import analyze_leave, validate_new_request


class DecisionIn(LeaveDecisionIn):
    request_id: int


class ProcessIn(BaseModel):
    process_id: int


class DocumentIn(BaseModel):
    document_id: int


class SignatureIn(DocumentIn):
    signer_email: str = Field(min_length=3, max_length=120)
    signer_name: str | None = Field(default=None, min_length=2, max_length=100)


SCHEMAS = {"leave_request": LeaveCreateIn, "onboarding": OnboardingIn, "offboarding": OffboardingIn,
           "leave_decision": DecisionIn, "confirm_hire": ProcessIn, "confirm_departure": ProcessIn,
           "approve_document": DocumentIn, "request_signature": SignatureIn, "authorize_departure": ProcessIn}
LABELS = {
    "leave_request": ("Trimite cererea de concediu", "Submit leave request", "Отправить заявку на отпуск"),
    "onboarding": ("Înregistrează angajarea", "Register new hire", "Оформить приём на работу"),
    "offboarding": ("Înregistrează plecarea", "Register departure", "Оформить увольнение"),
    "leave_decision": ("Decide cererea de concediu", "Decide leave request", "Принять решение по отпуску"),
    "confirm_hire": ("Confirmă angajarea", "Confirm hire", "Подтвердить найм"),
    "confirm_departure": ("Finalizează plecarea", "Complete departure", "Завершить увольнение"),
    "approve_document": ("Aprobă documentul", "Approve document", "Утвердить документ"),
    "request_signature": ("Trimite la semnat", "Send for signature", "Отправить на подпись"),
    "authorize_departure": ("Autorizează închiderea accesului la ora 18 în ultima zi", "Authorize access revocation at 18:00 on the last day", "Разрешить закрытие доступов в 18:00 последнего дня"),
}


def localized(values, lang):
    return values[{"ro": 0, "en": 1, "ru": 2}.get(lang, 0)]


def validate_action(db, actor, kind, payload, lang):
    if kind not in SCHEMAS:
        raise HTTPException(422, "action.invalid")
    try:
        data = SCHEMAS[kind].model_validate(payload)
    except ValidationError as exc:
        # Values may contain personal identifiers. Never echo invalid input back to the model.
        raise HTTPException(422, "action.fields:" + ",".join(".".join(map(str, e["loc"])) for e in exc.errors()))
    details = data.model_dump(mode="json")
    analysis = None
    if kind == "leave_request":
        emp = actor.employee
        if not emp or emp.status == "archived":
            raise HTTPException(403, "employee.archived")
        errors = validate_new_request(db, emp, data.leave_type, data.start_date, data.end_date)
        if errors:
            raise HTTPException(422, errors[0])
        analysis = analyze_leave(db, emp, data.leave_type, data.start_date, data.end_date)
        details["employee"] = emp.full_name
    elif kind == "onboarding":
        manager = db.get(Employee, data.manager_id)
        if actor.role not in ("admin", "manager") or not manager:
            raise HTTPException(403, "auth.forbidden")
        if actor.role == "manager" and manager.id != actor.employee_id and not manages(db, actor, manager):
            raise HTTPException(403, "onboarding.manager_scope")
        if not db.get(Department, data.department_id):
            raise HTTPException(422, "onboarding.invalid_department")
        details["manager"] = manager.full_name
    elif kind == "offboarding":
        emp = db.get(Employee, data.employee_id)
        if not emp or actor.role not in ("admin", "manager"):
            raise HTTPException(403, "auth.forbidden")
        if actor.role == "manager" and not manages(db, actor, emp):
            raise HTTPException(403, "offboarding.not_your_team")
        details["employee"] = emp.full_name
    elif kind == "leave_decision":
        req = db.get(LeaveRequest, data.request_id)
        if not req or not manages(db, actor, req.employee):
            raise HTTPException(403, "leave.not_your_team")
        if req.status != "pending":
            raise HTTPException(409, "leave.already_decided")
        analysis = analyze_leave(db, req.employee, req.leave_type, req.start_date, req.end_date, exclude_request_id=req.id)
        details.update(employee=req.employee.full_name, start_date=str(req.start_date), end_date=str(req.end_date))
    else:
        doc = db.get(Document, data.document_id) if hasattr(data, "document_id") else None
        p = db.get(Process, doc.process_id if doc else getattr(data, "process_id", -1))
        if not p or (hasattr(data, "document_id") and not doc):
            raise HTTPException(404, "process.not_found")
        if kind in ("confirm_hire", "confirm_departure", "authorize_departure"):
            if not manages(db, actor, p.employee):
                raise HTTPException(403, "process.not_your_team")
            expected = ("onboarding", "pending_approval") if kind == "confirm_hire" else ("offboarding", "awaiting_confirmation")
            if kind == "authorize_departure":
                if p.kind != "offboarding" or p.approved_at or p.status not in ("in_progress", "awaiting_confirmation"):
                    raise HTTPException(409, "process.invalid_state")
                details["last_day"] = str(p.key_date)
            elif (p.kind, p.status) != expected:
                raise HTTPException(409, "process.invalid_state")
        elif actor.role != "admin" and not manages(db, actor, p.employee):
            raise HTTPException(403, "auth.forbidden")
        if p.status in ("completed", "cancelled"):
            raise HTTPException(409, "process.closed")
        details["employee"] = p.employee.full_name
        if doc:
            if doc.kind != "draft":
                raise HTTPException(422, "document.not_editable")
            details.update(document=getattr(doc, f"title_{lang}"), content=doc.content, updated_at=doc.updated_at.isoformat())
            if kind == "request_signature":
                from ..config import settings
                from ..schemas import EMAIL_RE
                if doc.status != "approved" or not EMAIL_RE.fullmatch(data.signer_email):
                    raise HTTPException(422, "action.signature_needs_approved_document")
                if not data.signer_name:
                    if data.signer_email.lower() in (p.employee.email.lower(), (p.employee.personal_email or "").lower()):
                        data.signer_name = p.employee.full_name
                    else:
                        raise HTTPException(422, "action.signer_name_required")
                details["signer_name"] = data.signer_name
                details["provider"] = settings.esign_provider
    # Keep sensitive absence types out of colleague details returned to the language model.
    if analysis:
        analysis = {k: analysis[k] for k in ("working_days", "balance", "checks", "recommendation")}
    return data, {"title": localized(LABELS[kind], lang), "details": details, "analysis": analysis}


def proposal_out(p):
    return {"id": p.id, "kind": p.kind, "status": p.status, "expires_at": p.expires_at.isoformat(),
            **json.loads(p.preview_json), "result": json.loads(p.result_json) if p.result_json else None}


def prepare(db, actor, kind, payload, lang="ro"):
    data, preview = validate_action(db, actor, kind, payload, lang)
    canonical = json.dumps(data.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
    existing = db.scalar(select(ActionProposal).where(ActionProposal.user_id == actor.id, ActionProposal.kind == kind,
        ActionProposal.payload_json == canonical, ActionProposal.status == "pending", ActionProposal.expires_at > now()))
    if existing:
        return proposal_out(existing)
    p = ActionProposal(id=str(uuid.uuid4()), user_id=actor.id, kind=kind, payload_json=canonical,
                       preview_json=json.dumps(preview, ensure_ascii=False), lang=lang,
                       expires_at=now() + timedelta(minutes=30), status="pending")
    db.add(p)
    db.flush()
    log_action(db, actor, "action.prepared", "action", None, proposal=p.id, kind=kind)
    return proposal_out(p)


async def execute(db, actor, proposal_id):
    p = db.get(ActionProposal, proposal_id)
    if not p or p.user_id != actor.id:
        raise HTTPException(404, "action.not_found")
    if p.status == "executed":
        return proposal_out(p)
    if p.status != "pending" or p.expires_at <= now():
        raise HTTPException(409, "action.expired")
    # Claim and business changes are committed together. A crash rolls both back.
    claimed = db.execute(update(ActionProposal).where(ActionProposal.id == p.id, ActionProposal.status == "pending")
                         .values(status="executing"))
    if claimed.rowcount != 1:
        raise HTTPException(409, "action.already_executed")
    data, fresh = validate_action(db, actor, p.kind, json.loads(p.payload_json), p.lang)
    old = json.loads(p.preview_json)
    # Require a new preview if a document or the decision analysis changed.
    if fresh != old:
        raise HTTPException(409, "action.preview_changed")
    from . import processes as svc
    from . import leave_flow
    result = {}
    if p.kind == "leave_request":
        req = await leave_flow.create_request(db, actor, data, p.lang)
        result = {"url": "/leave", "request_id": req["id"]}
    elif p.kind == "leave_decision":
        req = leave_flow.decide(db, actor, data.request_id, data)
        result = {"url": "/leave?tab=approvals", "request_id": req["id"]}
    elif p.kind in ("onboarding", "offboarding"):
        fn = svc.create_onboarding if p.kind == "onboarding" else svc.create_offboarding
        process = await fn(db, actor, data, p.lang)
        result = {"url": f"/{p.kind}/{process.id}"}
    elif p.kind == "authorize_departure":
        process = db.get(Process, data.process_id)
        process.approved_by_id, process.approved_at = actor.id, now()
        from .automation import on_departure_authorized
        on_departure_authorized(db, process)
        result = {"url": f"/offboarding/{process.id}"}
    elif p.kind in ("confirm_hire", "confirm_departure"):
        process = db.get(Process, data.process_id)
        fn = svc.approve_onboarding if p.kind == "confirm_hire" else svc.confirm_offboarding
        fn(db, actor, process)
        result = {"url": f"/{process.kind}/{process.id}"}
    else:
        doc = db.get(Document, data.document_id)
        if p.kind == "approve_document":
            doc.status, doc.updated_at = "approved", now()
            log_action(db, actor, "document.updated", "document", doc.id, status="approved")
            from .automation import on_document_change
            on_document_change(db, doc)
        else:
            from .automation import enqueue
            from ..config import settings
            fingerprint = hashlib.sha256(((doc.content or "") + "\n" + data.signer_email.lower() + "\n" + data.signer_name).encode()).hexdigest()
            enqueue(db, f"esign:{doc.id}:{fingerprint}", "esign.request", {
                "document_id": doc.id, "signer_email": data.signer_email,
                "signer_name": data.signer_name, "provider": settings.esign_provider,
                "title": doc.title_ro, "content": doc.content}, process_id=doc.process_id)
        result = {"url": f"/{doc.process.kind}/{doc.process_id}"}
    p.status, p.result_json = "executed", json.dumps(result)
    log_action(db, actor, "action.executed", "action", None, proposal=p.id, kind=p.kind)
    db.flush()
    return proposal_out(p)
