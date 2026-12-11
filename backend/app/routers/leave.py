import json
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..activity import approver_user_ids, log_action, notify, user_for_employee
from ..ai import generators as gen
from ..database import get_db
from ..models import Department, Employee, LeaveRequest, now
from ..schemas import LeaveAnalyzeIn, LeaveCreateIn, LeaveDecisionIn
from ..security import CurrentUser, can_view_employee, get_current_user, manages, require_roles
from ..serializers import employee_brief, leave_out, leave_type_for
from ..services.leave import analyze_leave, leave_balance, validate_new_request
from ..services.workdays import holidays_between

router = APIRouter(prefix="/api/leave", tags=["leave"])
Lang = Literal["ro", "en", "ru"]


def _own_employee(current: CurrentUser) -> Employee:
    if not current.employee:
        raise HTTPException(400, "employee.no_profile")
    if current.employee.status == "archived":
        raise HTTPException(403, "employee.archived")
    return current.employee


@router.get("/balance")
def balance(year: int | None = None, db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    emp = _own_employee(current)
    return leave_balance(db, emp, year or date.today().year)


@router.post("/analyze")
def analyze(body: LeaveAnalyzeIn, db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    """Live preview while the employee fills in the form. Nothing is saved."""
    emp = _own_employee(current)
    errors = validate_new_request(db, emp, body.leave_type, body.start_date, body.end_date)
    if "leave.end_before_start" in errors:
        return {"errors": errors, "analysis": None}
    return {"errors": errors, "analysis": analyze_leave(db, emp, body.leave_type, body.start_date, body.end_date)}


@router.post("/requests")
async def create_request(body: LeaveCreateIn, lang: Lang = "ro", db: Session = Depends(get_db),
                         current: CurrentUser = Depends(get_current_user)):
    emp = _own_employee(current)
    errors = validate_new_request(db, emp, body.leave_type, body.start_date, body.end_date)
    if errors:
        raise HTTPException(422, errors[0])
    analysis = analyze_leave(db, emp, body.leave_type, body.start_date, body.end_date)
    if any(c["level"] == "block" and c["code"] == "family_limit" for c in analysis["checks"]):
        raise HTTPException(422, "leave.family_limit")
    explanation = await gen.leave_explanation(analysis, body.comment, lang)
    req = LeaveRequest(employee_id=emp.id, leave_type=body.leave_type, start_date=body.start_date, end_date=body.end_date,
                       working_days=analysis["working_days"], comment=body.comment, status="pending",
                       analysis_json=json.dumps(analysis, ensure_ascii=False), ai_explanation=explanation.text,
                       ai_mode=explanation.mode)
    db.add(req)
    db.flush()
    log_action(db, current, "leave.requested", "leave", req.id, employee=emp.full_name, type=body.leave_type,
               start=body.start_date.isoformat(), end=body.end_date.isoformat(), days=analysis["working_days"],
               recommendation=analysis["recommendation"])
    period_ro = f"{gen.fmt_date(body.start_date, 'ro')} - {gen.fmt_date(body.end_date, 'ro')}"
    period_en = f"{gen.fmt_date(body.start_date, 'en')} - {gen.fmt_date(body.end_date, 'en')}"
    period_ru = f"{gen.fmt_date(body.start_date, 'ru')} - {gen.fmt_date(body.end_date, 'ru')}"
    n = analysis["working_days"]
    notify(db, approver_user_ids(db, emp),
           (f"Cerere de concediu: {emp.full_name}", f"Leave request: {emp.full_name}", f"Заявка на отпуск: {emp.full_name}"),
           (f"{n} zile lucrătoare, {period_ro}", f"{n} working days, {period_en}", f"Рабочих дней: {n}, {period_ru}"),
           "/leave?tab=approvals", skip_user_id=current.id)
    db.commit()
    return leave_out(db, req, current, analysis)


@router.get("/requests")
def list_requests(
    scope: Literal["mine", "approvals"] = "mine",
    status: str | None = Query(default=None, pattern="^(pending|approved|rejected|cancelled)$"),
    lang: Lang = "ro",
    db: Session = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
):
    q = select(LeaveRequest).join(Employee)
    if status:
        q = q.where(LeaveRequest.status == status)
    if scope == "mine":
        emp = _own_employee(current)
        rows = db.scalars(q.where(LeaveRequest.employee_id == emp.id).order_by(LeaveRequest.start_date.desc())).all()
        return [leave_out(db, r, current, r.analysis, lang) for r in rows]

    if current.role not in ("manager", "admin"):
        raise HTTPException(403, "auth.forbidden")
    rows = db.scalars(q.order_by(LeaveRequest.created_at.desc())).all()
    out = []
    for r in rows:
        if current.role == "manager" and not manages(db, current, r.employee):
            continue
        # Pending requests are re-analysed on every read so the manager sees today's situation.
        analysis = analyze_leave(db, r.employee, r.leave_type, r.start_date, r.end_date, exclude_request_id=r.id) \
            if r.status == "pending" else r.analysis
        item = leave_out(db, r, current, analysis, lang)
        item["can_decide"] = r.status == "pending" and manages(db, current, r.employee)
        out.append(item)
    out.sort(key=lambda x: (x["status"] != "pending", x["start_date"]))
    return out


@router.post("/requests/{request_id}/decision")
def decide(request_id: int, body: LeaveDecisionIn, db: Session = Depends(get_db),
           current: CurrentUser = Depends(require_roles("manager"))):
    r = db.get(LeaveRequest, request_id)
    if not r:
        raise HTTPException(404, "leave.not_found")
    if not manages(db, current, r.employee):
        raise HTTPException(403, "leave.not_your_team")
    if r.status != "pending":
        raise HTTPException(409, "leave.already_decided")
    analysis = analyze_leave(db, r.employee, r.leave_type, r.start_date, r.end_date, exclude_request_id=r.id)
    if body.decision == "approve" and r.leave_type == "annual" and analysis["balance"]["after"] < 0:
        raise HTTPException(409, "leave.insufficient_balance")
    r.status = "approved" if body.decision == "approve" else "rejected"
    r.decided_by_id = current.id
    r.decided_at = now()
    r.decision_comment = (body.comment or "").strip() or None
    r.analysis_json = json.dumps(analysis, ensure_ascii=False)  # snapshot at decision time
    followed = (analysis["recommendation"] == "approve") == (body.decision == "approve")
    log_action(db, current, f"leave.{r.status}", "leave", r.id, employee=r.employee.full_name, days=r.working_days,
               start=r.start_date.isoformat(), end=r.end_date.isoformat(), recommendation=analysis["recommendation"],
               followed_recommendation=followed)
    uid = user_for_employee(db, r.employee_id)
    if uid:
        ok = r.status == "approved"
        note = f": {r.decision_comment}" if r.decision_comment else ""
        period = {lg: f"{gen.fmt_date(r.start_date, lg)} - {gen.fmt_date(r.end_date, lg)}{note}" for lg in ("ro", "en", "ru")}
        notify(db, [uid],
               ("Cererea de concediu a fost aprobată" if ok else "Cererea de concediu a fost respinsă",
                "Your leave request was approved" if ok else "Your leave request was rejected",
                "Ваша заявка на отпуск одобрена" if ok else "Ваша заявка на отпуск отклонена"),
               (period["ro"], period["en"], period["ru"]),
               "/leave")
    db.commit()
    out = leave_out(db, r, current, analysis)
    out["balance_after"] = leave_balance(db, r.employee, r.start_date.year)
    return out


@router.post("/requests/{request_id}/cancel")
def cancel(request_id: int, db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    r = db.get(LeaveRequest, request_id)
    if not r or r.employee_id != current.employee_id:
        raise HTTPException(404, "leave.not_found")
    if r.status != "pending":
        raise HTTPException(409, "leave.only_pending_cancel")
    r.status = "cancelled"
    log_action(db, current, "leave.cancelled", "leave", r.id, employee=r.employee.full_name)
    db.commit()
    return leave_out(db, r, current)


@router.post("/requests/{request_id}/explain")
async def explain(request_id: int, lang: Lang = "ro", db: Session = Depends(get_db),
                  current: CurrentUser = Depends(require_roles("manager", "admin"))):
    r = db.get(LeaveRequest, request_id)
    if not r:
        raise HTTPException(404, "leave.not_found")
    if current.role == "manager" and not manages(db, current, r.employee):
        raise HTTPException(403, "leave.not_your_team")
    analysis = analyze_leave(db, r.employee, r.leave_type, r.start_date, r.end_date, exclude_request_id=r.id) \
        if r.status == "pending" else r.analysis
    result = await gen.leave_explanation(analysis, r.comment, lang)
    r.ai_explanation, r.ai_mode = result.text, result.mode
    log_action(db, current, "ai.leave_explained", "leave", r.id, mode=result.mode)
    db.commit()
    return {"ai_explanation": result.text, "ai_mode": result.mode, "error": result.error}


@router.get("/calendar")
def calendar(
    start: date,
    end: date,
    department_id: int | None = None,
    db: Session = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
):
    if end < start or (end - start).days > 100:
        raise HTTPException(422, "calendar.range")
    q = select(LeaveRequest).join(Employee).where(
        LeaveRequest.status.in_(("approved", "pending")), LeaveRequest.start_date <= end, LeaveRequest.end_date >= start,
        Employee.status != "archived")
    people_q = select(Employee).where(Employee.status != "archived")
    if department_id:
        q = q.where(Employee.department_id == department_id)
        people_q = people_q.where(Employee.department_id == department_id)
    entries = []
    for r in db.scalars(q.order_by(LeaveRequest.start_date)):
        entries.append({"id": r.id, "employee_id": r.employee_id, "start_date": r.start_date.isoformat(),
                        "end_date": r.end_date.isoformat(), "status": r.status, "leave_type": leave_type_for(db, r, current),
                        "working_days": r.working_days})
    people = [employee_brief(e) for e in db.scalars(people_q.order_by(Employee.department_id, Employee.last_name))]
    departments = [{"id": d.id, "name_ro": d.name_ro, "name_en": d.name_en, "name_ru": d.name_ru, "min_coverage": d.min_coverage}
                   for d in db.scalars(select(Department).order_by(Department.id))]
    return {"start": start.isoformat(), "end": end.isoformat(), "entries": entries, "people": people,
            "departments": departments, "holidays": holidays_between(start - timedelta(days=0), end)}


@router.get("/requests/{request_id}")
def get_request(request_id: int, lang: Lang = "ro", db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    r = db.get(LeaveRequest, request_id)
    if not r or not (current.role == "admin" or can_view_employee(db, current, r.employee)):
        raise HTTPException(404, "leave.not_found")
    return leave_out(db, r, current, r.analysis, lang)
