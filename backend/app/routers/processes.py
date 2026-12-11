import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..activity import log_action
from ..ai.assistant import chat
from ..ai.tools import Toolbox
from ..database import get_db
from ..i18n import ViewLang
from ..models import Document, Employee, Process, Task, User, now
from ..schemas import ChatIn, DocumentUpdateIn, OffboardingIn, OnboardingIn, TaskUpdateIn
from ..security import CurrentUser, can_view_employee, get_current_user, manages, require_roles
from ..serializers import process_full
from ..services import processes as svc

router = APIRouter(prefix="/api", tags=["processes"])
Lang = Literal["ro", "en", "ru"]


def _load(db: Session, process_id: int, current: CurrentUser) -> Process:
    p = db.get(Process, process_id)
    if not p:
        raise HTTPException(404, "process.not_found")
    assigned = current.employee_id is not None and any(t.assignee_employee_id == current.employee_id for t in p.tasks)
    if not (current.role == "admin" or can_view_employee(db, current, p.employee) or assigned):
        raise HTTPException(403, "auth.forbidden")
    return p


@router.get("/processes/{process_id}")
def get_process(lang: ViewLang, process_id: int, db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    return process_full(db, _load(db, process_id, current), current, lang)


@router.post("/onboarding")
async def create_onboarding(body: OnboardingIn, lang: Lang = "ro", db: Session = Depends(get_db),
                            current: CurrentUser = Depends(require_roles("admin", "manager"))):
    if current.role == "manager":
        manager = db.get(Employee, body.manager_id)
        # A manager can hire into their own reporting line only.
        if not manager or (manager.id != current.employee_id and not manages(db, current, manager)):
            raise HTTPException(403, "onboarding.manager_scope")
    process = await svc.create_onboarding(db, current, body, lang)
    db.commit()
    return process_full(db, process, current, lang)


@router.post("/offboarding")
async def create_offboarding(body: OffboardingIn, lang: Lang = "ro", db: Session = Depends(get_db),
                             current: CurrentUser = Depends(require_roles("admin", "manager"))):
    emp = db.get(Employee, body.employee_id)
    if current.role == "manager" and (not emp or not manages(db, current, emp)):
        raise HTTPException(403, "offboarding.not_your_team")
    process = await svc.create_offboarding(db, current, body, lang)
    db.commit()
    return process_full(db, process, current, lang)


@router.post("/processes/{process_id}/approve")
def approve(lang: ViewLang, process_id: int, db: Session = Depends(get_db), current: CurrentUser = Depends(require_roles("manager"))):
    p = _load(db, process_id, current)
    if not manages(db, current, p.employee):
        raise HTTPException(403, "process.not_your_team")
    svc.approve_onboarding(db, current, p)
    db.commit()
    return process_full(db, p, current, lang)


@router.post("/processes/{process_id}/cancel")
def cancel(lang: ViewLang, process_id: int, db: Session = Depends(get_db), current: CurrentUser = Depends(require_roles("manager", "admin"))):
    """Withdraw an onboarding (for example the candidate declined). The profile is archived, not deleted."""
    p = _load(db, process_id, current)
    if p.kind != "onboarding" or p.status not in ("pending_approval", "in_progress"):
        raise HTTPException(409, "process.invalid_state")
    if current.role == "manager" and not manages(db, current, p.employee):
        raise HTTPException(403, "process.not_your_team")
    p.status = "cancelled"
    p.completed_at = now()
    p.employee.status = "archived"
    p.employee.archived_at = now()
    user = db.query(User).filter(User.employee_id == p.employee_id).first()
    if user:
        user.is_active = False
    from ..services.automation import on_hire_cancelled
    on_hire_cancelled(db, p)
    log_action(db, current, "onboarding.cancelled", "process", p.id, employee=p.employee.full_name)
    db.commit()
    return process_full(db, p, current, lang)


@router.post("/processes/{process_id}/confirm")
def confirm(lang: ViewLang, process_id: int, db: Session = Depends(get_db), current: CurrentUser = Depends(require_roles("manager"))):
    p = _load(db, process_id, current)
    if not manages(db, current, p.employee):
        raise HTTPException(403, "process.not_your_team")
    svc.confirm_offboarding(db, current, p)
    db.commit()
    return process_full(db, p, current, lang)


@router.patch("/tasks/{task_id}")
def update_task(lang: ViewLang, task_id: int, body: TaskUpdateIn, db: Session = Depends(get_db),
                current: CurrentUser = Depends(get_current_user)):
    t = db.get(Task, task_id)
    if not t:
        raise HTTPException(404, "task.not_found")
    svc.set_task_status(db, current, t, body.done)
    db.commit()
    return process_full(db, t.process, current, lang)


@router.post("/processes/{process_id}/phases/{phase}/complete")
def complete_phase(lang: ViewLang, process_id: int, phase: str, db: Session = Depends(get_db),
                   current: CurrentUser = Depends(get_current_user)):
    p = _load(db, process_id, current)
    count = 0
    for t in p.tasks:
        if t.phase == phase and t.status == "todo" and svc.can_complete_task(db, current, t):
            svc.set_task_status(db, current, t, True)
            count += 1
    if not count:
        raise HTTPException(409, "task.nothing_to_complete")
    db.commit()
    return process_full(db, p, current, lang)


@router.patch("/documents/{document_id}")
def update_document(lang: ViewLang, document_id: int, body: DocumentUpdateIn, db: Session = Depends(get_db),
                    current: CurrentUser = Depends(require_roles("admin", "manager"))):
    d = db.get(Document, document_id)
    if not d:
        raise HTTPException(404, "document.not_found")
    p = _load(db, d.process_id, current)
    if current.role != "admin" and not manages(db, current, p.employee):
        raise HTTPException(403, "auth.forbidden")
    if p.status in ("completed", "cancelled"):
        raise HTTPException(409, "process.closed")
    if body.status:
        allowed = {"required": {"pending", "received"}, "draft": {"draft", "approved"}}[d.kind]
        if body.status not in allowed:
            raise HTTPException(422, "document.invalid_status")
        d.status = body.status
    if body.content is not None:
        if d.kind != "draft":
            raise HTTPException(422, "document.not_editable")
        d.content = body.content
        if body.status != "approved":
            d.status = "draft"
        if d.code == "welcome_email":
            p.welcome_email = body.content
            if p.ai_facts_json:  # a person edited it: stop rebuilding the template text
                facts = json.loads(p.ai_facts_json)
                facts["_welcome_edited"] = True
                p.ai_facts_json = json.dumps(facts, ensure_ascii=False)
    d.updated_at = now()
    from ..services.automation import on_document_change
    on_document_change(db, d)
    log_action(db, current, "document.updated", "document", d.id, document=d.title_ro, employee=p.employee.full_name,
               status=d.status, edited=body.content is not None)
    db.commit()
    return process_full(db, p, current, lang)


@router.post("/assistant/chat")
async def assistant_chat(body: ChatIn, lang: Lang = "ro", db: Session = Depends(get_db),
                         current: CurrentUser = Depends(get_current_user)):
    toolbox = Toolbox(db, current, lang)
    history = [m.model_dump() for m in body.messages]
    result = await chat(toolbox, history)
    result["proposals"] = list({p["id"]: p for p in toolbox.proposals}.values())
    result["sources"] = getattr(toolbox, "sources", [])
    log_action(db, current, "ai.assistant_query", None, None, mode=result["mode"], tools=result.get("tools_used", []),
               question=body.messages[-1].content[:160])
    db.commit()
    return result
