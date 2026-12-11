"""Dashboard metrics and rule-based insights. No AI here: the AI brief only rephrases these."""

from collections import Counter
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai.generators import fmt_date
from ..models import AuditLog, Department, Employee, LeaveRequest, Process, Task
from .leave import department_members, leave_balance
from .processes import process_progress
from .workdays import count_working_days, working_days


def on_leave_today(db: Session, today: date) -> list[LeaveRequest]:
    return list(db.scalars(select(LeaveRequest).join(Employee).where(
        LeaveRequest.status == "approved", LeaveRequest.start_date <= today, LeaveRequest.end_date >= today,
        Employee.status != "archived")))


def coverage_risks(db: Session, today: date, horizon_days: int = 30) -> list[dict]:
    end = today + timedelta(days=horizon_days)
    risks = []
    for dept in db.scalars(select(Department)):
        leaves = list(db.scalars(select(LeaveRequest).join(Employee).where(
            Employee.department_id == dept.id, LeaveRequest.status.in_(("approved", "pending")),
            LeaveRequest.start_date <= end, LeaveRequest.end_date >= today)))
        if not leaves:
            continue
        bad_days = []
        for d in working_days(today, end):
            size = len(department_members(db, dept.id, d))
            if size < 2:
                continue
            absent = sum(1 for r in leaves if r.start_date <= d <= r.end_date)
            if (size - absent) / size < dept.min_coverage:
                bad_days.append(d)
        if bad_days:
            risks.append({"department": dept, "days": bad_days})
    return risks


def build_insights(db: Session, today: date | None = None) -> list[dict]:
    today = today or date.today()
    out: list[dict] = []

    def add(severity, text_ro, text_en, text_ru, link=None, kind="info"):
        out.append({"severity": severity, "text_ro": text_ro, "text_en": text_en, "text_ru": text_ru, "link": link, "kind": kind})

    pending = list(db.scalars(select(LeaveRequest).where(LeaveRequest.status == "pending")))
    old = [r for r in pending if (date.today() - r.created_at.date()).days >= 2]
    if old:
        add("high", f"{len(old)} cereri de concediu așteaptă decizia de cel puțin 2 zile.",
            f"{len(old)} leave requests have been waiting for a decision for 2+ days.",
            f"Заявки на отпуск ждут решения 2 дня и дольше: {len(old)}.", "/leave?tab=approvals", "leave")

    for risk in coverage_risks(db, today):
        d = risk["department"]
        days = risk["days"]
        span_ro = fmt_date(days[0], "ro") if len(days) == 1 else f"{fmt_date(days[0], 'ro')} - {fmt_date(days[-1], 'ro')}"
        span_en = fmt_date(days[0], "en") if len(days) == 1 else f"{fmt_date(days[0], 'en')} - {fmt_date(days[-1], 'en')}"
        span_ru = fmt_date(days[0], "ru") if len(days) == 1 else f"{fmt_date(days[0], 'ru')} - {fmt_date(days[-1], 'ru')}"
        add("high", f"{d.name_ro}: sub pragul minim de prezență în {len(days)} zile lucrătoare ({span_ro}), inclusiv cereri în așteptare.",
            f"{d.name_en}: below minimum staffing on {len(days)} working days ({span_en}), pending requests included.",
            f"{d.name_ru}: присутствие ниже минимума в {len(days)} раб. дн. ({span_ru}), с учётом заявок на рассмотрении.",
            "/leave?tab=calendar", "coverage")

    for p in db.scalars(select(Process).where(Process.status == "pending_approval")):
        add("medium", f"Angajarea {p.employee.full_name} ({p.employee.position}) așteaptă confirmarea managerului.",
            f"The hire of {p.employee.full_name} ({p.employee.position}) is waiting for manager confirmation.",
            f"Найм {p.employee.full_name} ({p.employee.position}) ждёт подтверждения руководителя.",
            f"/onboarding/{p.id}", "onboarding")

    for p in db.scalars(select(Process).where(Process.status.in_(("in_progress", "awaiting_confirmation")))):
        prog = process_progress(p)
        open_tasks = prog["total"] - prog["done"]
        if p.kind == "offboarding":
            days_left = (p.key_date - today).days
            if p.status == "awaiting_confirmation":
                add("medium", f"Offboarding-ul pentru {p.employee.full_name} este gata de confirmare.",
                    f"Offboarding for {p.employee.full_name} is ready to be confirmed.",
                    f"Офбординг {p.employee.full_name} готов к подтверждению.", f"/offboarding/{p.id}", "offboarding")
            elif days_left <= 14:
                add("high" if days_left <= 5 else "medium",
                    f"{p.employee.full_name} pleacă în {days_left} zile; {open_tasks} sarcini deschise (echipament, acces, predare).",
                    f"{p.employee.full_name} leaves in {days_left} days; {open_tasks} open tasks (equipment, access, handover).",
                    f"{p.employee.full_name} уходит через {days_left} дн.; открытых задач: {open_tasks} (оборудование, доступы, передача дел).",
                    f"/offboarding/{p.id}", "offboarding")
        if prog["overdue"]:
            add("medium", f"{prog['overdue']} sarcini întârziate în {'onboarding' if p.kind == 'onboarding' else 'offboarding'}-ul pentru {p.employee.full_name}.",
                f"{prog['overdue']} overdue tasks in the {p.kind} of {p.employee.full_name}.",
                f"Просроченные задачи в {'онбординге' if p.kind == 'onboarding' else 'офбординге'} {p.employee.full_name}: {prog['overdue']}.",
                f"/{p.kind}/{p.id}", p.kind)
        if p.kind == "onboarding":
            missing = sum(1 for d in p.documents if d.kind == "required" and d.status != "received")
            starts_in = (p.key_date - today).days
            if 0 <= starts_in <= 21 and missing:
                add("medium", f"{p.employee.full_name} începe pe {fmt_date(p.key_date, 'ro')}; lipsesc {missing} documente de angajare.",
                    f"{p.employee.full_name} starts on {fmt_date(p.key_date, 'en')}; {missing} hiring documents are missing.",
                    f"{p.employee.full_name} выходит {fmt_date(p.key_date, 'ru')}; не хватает документов для приёма: {missing}.",
                    f"/onboarding/{p.id}", "onboarding")

    year_end = date(today.year, 12, 31)
    if (year_end - today).days <= 60:
        heavy = []
        for e in db.scalars(select(Employee).where(Employee.status.in_(("active", "onboarding")))):
            bal = leave_balance(db, e, today.year)
            if bal["available"] >= 8:
                heavy.append((e, bal["available"]))
        if heavy:
            heavy.sort(key=lambda x: -x[1])
            names = ", ".join(f"{e.full_name} ({n})" for e, n in heavy[:3])
            add("low", f"{len(heavy)} angajați au cel puțin 8 zile de concediu neefectuate până la final de an: {names}.",
                f"{len(heavy)} employees still have 8+ unused leave days before year end: {names}.",
                f"Сотрудников с 8+ неиспользованными днями отпуска до конца года: {len(heavy)}. Больше всего: {names}.",
                "/employees", "leave")

    order = {"high": 0, "medium": 1, "low": 2}
    out.sort(key=lambda i: order[i["severity"]])
    return out


def dashboard_stats(db: Session, today: date | None = None) -> dict:
    today = today or date.today()
    employees = list(db.scalars(select(Employee)))
    current = [e for e in employees if e.status != "archived"]
    leave_now = on_leave_today(db, today)
    pending_leave = db.scalars(select(LeaveRequest).where(LeaveRequest.status == "pending")).all()
    processes = list(db.scalars(select(Process)))
    onboarding_open = [p for p in processes if p.kind == "onboarding" and p.status in ("pending_approval", "in_progress")]
    offboarding_open = [p for p in processes if p.kind == "offboarding" and p.status in ("in_progress", "awaiting_confirmation")]
    approvals_waiting = len(pending_leave) + sum(1 for p in processes if p.status in ("pending_approval", "awaiting_confirmation"))

    by_dept = Counter(e.department_id for e in current)
    departments = [{"id": d.id, "name_ro": d.name_ro, "name_en": d.name_en, "name_ru": d.name_ru, "count": by_dept.get(d.id, 0)}
                   for d in db.scalars(select(Department).order_by(Department.id))]

    year_start = date(today.year, 1, 1)
    leave_by_type = Counter()
    decided = db.scalars(select(LeaveRequest).where(LeaveRequest.status.in_(("approved", "rejected")))).all()
    for r in decided:
        if r.status == "approved" and r.end_date >= year_start and r.start_date.year <= today.year:
            leave_by_type[r.leave_type] += count_working_days(max(r.start_date, year_start), min(r.end_date, date(today.year, 12, 31)))
    hours = [(r.decided_at - r.created_at).total_seconds() / 3600 for r in decided if r.decided_at]
    approved_n = sum(1 for r in decided if r.status == "approved")

    tasks = list(db.scalars(select(Task)))
    by_exec = Counter(t.executor for t in tasks)
    return {
        "today": today.isoformat(),
        "kpis": {
            "active_employees": len(current),
            "on_leave_today": len(leave_now),
            "approvals_waiting": approvals_waiting,
            "pending_leave": len(pending_leave),
            "new_hires": len(onboarding_open),
            "upcoming_departures": len(offboarding_open),
        },
        "on_leave_today": [{"name": r.employee.full_name, "type": r.leave_type, "until": r.end_date.isoformat()} for r in leave_now],
        "departments": departments,
        "leave_days_by_type": dict(leave_by_type),
        "leave_decisions": {
            "decided": len(decided),
            "approval_rate": round(approved_n * 100 / len(decided)) if decided else 0,
            "avg_hours_to_decision": round(sum(hours) / len(hours), 1) if hours else None,
        },
        "automation": {
            "tasks_total": len(tasks),
            "auto": by_exec.get("auto", 0),
            "ai": by_exec.get("ai", 0),
            "human": by_exec.get("human", 0),
        },
        "processes": {
            "onboarding": [{"id": p.id, "name": p.employee.full_name, "position": p.employee.position,
                            "status": p.status, "date": p.key_date.isoformat(), **process_progress(p)} for p in onboarding_open],
            "offboarding": [{"id": p.id, "name": p.employee.full_name, "position": p.employee.position,
                             "status": p.status, "date": p.key_date.isoformat(), **process_progress(p)} for p in offboarding_open],
        },
    }


def recent_activity(db: Session, limit: int = 12, user_id: int | None = None) -> list[AuditLog]:
    # Sign-ins and role switches belong in the audit log, not in the activity feed.
    q = select(AuditLog).where(AuditLog.action.not_like("auth.%")).order_by(AuditLog.id.desc()).limit(limit)
    if user_id is not None:
        q = q.where(AuditLog.user_id == user_id)
    return list(db.scalars(q))
