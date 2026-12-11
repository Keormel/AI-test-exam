import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..activity import log_action
from ..config import settings
from ..database import get_db
from ..models import ActionProposal, AutomationPolicy, IntegrationJob, now
from ..security import CurrentUser, get_current_user, require_roles
from ..services.actions import execute, prepare, proposal_out
from ..services.automation import run_cycle
from ..services.connectors import connector_status

router = APIRouter(prefix="/api", tags=["automation"])


class PrepareIn(BaseModel):
    kind: str = Field(max_length=40)
    payload: dict


class PolicyIn(BaseModel):
    enabled: bool = False
    max_days: int = Field(default=3, ge=1, le=10)
    min_notice_days: int = Field(default=10, ge=5, le=90)


class RetryIn(BaseModel):
    resolution: Literal["retry", "confirmed_delivered"] = "retry"
    acknowledge_duplicate_risk: bool = False


class AlternativesIn(BaseModel):
    start_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    working_days_count: int = Field(ge=1, le=20)


@router.post("/leave/alternatives")
def alternatives(body: AlternativesIn, db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    from ..ai.tools import Toolbox, ToolError
    try:
        return Toolbox(db, current, "ro").find_leave_alternatives(body.start_date, body.working_days_count)
    except ToolError:
        raise HTTPException(422, "action.invalid")


@router.get("/assistant/actions")
def actions(db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    return [proposal_out(p) for p in db.scalars(select(ActionProposal).where(ActionProposal.user_id == current.id,
        ActionProposal.status == "pending", ActionProposal.expires_at > now()).order_by(ActionProposal.created_at.desc()).limit(20))]


@router.post("/assistant/actions")
def prepare_action(body: PrepareIn, lang: Literal["ro", "en", "ru"] = "ro", db: Session = Depends(get_db),
                   current: CurrentUser = Depends(get_current_user)):
    result = prepare(db, current, body.kind, body.payload, lang)
    db.commit()
    return result


@router.post("/assistant/actions/{proposal_id}/execute")
async def execute_action(proposal_id: str, db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    result = await execute(db, current, proposal_id)
    db.commit()
    return result


@router.post("/assistant/actions/{proposal_id}/cancel")
def cancel_action(proposal_id: str, db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    result = db.execute(update(ActionProposal).where(ActionProposal.id == proposal_id, ActionProposal.user_id == current.id,
                        ActionProposal.status == "pending").values(status="cancelled"))
    if result.rowcount != 1:
        raise HTTPException(409, "action.not_pending")
    log_action(db, current, "action.cancelled", None, None, proposal=proposal_id)
    db.commit()
    return {"ok": True}


@router.get("/automation/policy")
def policy(db: Session = Depends(get_db), current: CurrentUser = Depends(require_roles("manager"))):
    p = db.get(AutomationPolicy, current.id)
    return {"enabled": p.enabled, "max_days": p.max_days, "min_notice_days": p.min_notice_days} if p else PolicyIn().model_dump()


@router.put("/automation/policy")
def update_policy(body: PolicyIn, db: Session = Depends(get_db), current: CurrentUser = Depends(require_roles("manager"))):
    p = db.get(AutomationPolicy, current.id)
    if not p:
        p = AutomationPolicy(manager_user_id=current.id)
        db.add(p)
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    p.updated_at = now()
    log_action(db, current, "automation.policy_updated", None, None, **body.model_dump())
    db.commit()
    return body.model_dump()


@router.get("/automation/status")
def status(db: Session = Depends(get_db), current: CurrentUser = Depends(require_roles("admin"))):
    connectors = connector_status()
    if db.info.get("sandbox_id"):
        connectors = {key: False for key in connectors}
        return {"worker_enabled": False, "interval_seconds": settings.worker_interval, "connectors": connectors}
    return {"worker_enabled": settings.worker_enabled, "interval_seconds": settings.worker_interval, "connectors": connectors}


@router.get("/automation/jobs")
def jobs(db: Session = Depends(get_db), current: CurrentUser = Depends(require_roles("admin"))):
    return [{"id": j.id, "operation": j.operation, "status": j.status, "attempts": j.attempts,
        "run_after": j.run_after.isoformat(), "last_error": j.last_error, "process_id": j.process_id,
        "external_id": j.external_id, "result": json.loads(j.result_json) if j.result_json else None}
        for j in db.scalars(select(IntegrationJob).order_by(IntegrationJob.id.desc()).limit(100))]


@router.post("/automation/run")
async def run(db: Session = Depends(get_db), current: CurrentUser = Depends(require_roles("admin"))):
    if db.info.get("sandbox_id"):
        raise HTTPException(409, "demo.external_disabled")
    return await run_cycle()


@router.post("/automation/jobs/{job_id}/retry")
def retry(job_id: int, body: RetryIn, db: Session = Depends(get_db), current: CurrentUser = Depends(require_roles("admin"))):
    job = db.get(IntegrationJob, job_id)
    if not job or job.status not in ("blocked", "failed", "needs_review", "retry"):
        raise HTTPException(409, "automation.not_retryable")
    if body.resolution == "confirmed_delivered":
        if job.status != "needs_review" or not job.operation.startswith("email."):
            raise HTTPException(422, "automation.invalid_resolution")
        job.status = "succeeded"
        job.result_json = json.dumps({"verified": True, "state": "delivery_confirmed_by_admin", "user_id": current.id})
    else:
        if job.status == "needs_review" and not body.acknowledge_duplicate_risk:
            raise HTTPException(409, "automation.delivery_uncertain")
        job.status, job.attempts, job.run_after = "queued", 0, now()
    job.last_error = None
    log_action(db, current, "integration.reconciled", "job", job.id, resolution=body.resolution)
    db.commit()
    return {"ok": True}
