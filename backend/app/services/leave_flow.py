import json
from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..activity import approver_user_ids, log_action, notify, user_for_employee
from ..ai import generators as gen
from ..models import LeaveRequest, now
from ..schemas import LeaveCreateIn, LeaveDecisionIn
from ..security import CurrentUser, manages
from ..serializers import leave_out
from .leave import analyze_leave, leave_balance, validate_new_request


async def create_request(db: Session, current: CurrentUser, body: LeaveCreateIn, lang: str):
    emp = current.employee
    if not emp or emp.status == "archived":
        raise HTTPException(403, "employee.archived")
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
    from .automation import on_leave_change
    on_leave_change(db, req)
    return leave_out(db, req, current, analysis)


def decide(db: Session, current: CurrentUser, request_id: int, body: LeaveDecisionIn):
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
    from .automation import on_leave_change
    on_leave_change(db, r)
    out = leave_out(db, r, current, analysis)
    out["balance_after"] = leave_balance(db, r.employee, r.start_date.year)
    return out

