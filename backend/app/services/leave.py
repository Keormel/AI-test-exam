"""Leave rules: balance, overlaps, team coverage and a rule-based recommendation.

Everything here is deterministic. The AI layer only explains these facts in plain
language; it never changes them and never decides.
"""

import math
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Employee, LeaveRequest
from .workdays import count_working_days, holidays_between, working_days

LEAVE_TYPES = ("annual", "sick", "unpaid", "family", "parental")
FAMILY_EVENT_MAX_DAYS = 5
MIN_NOTICE_WORKING_DAYS = 5
ACTIVE_LEAVE_STATUSES = ("pending", "approved")


def days_in_year(req_start: date, req_end: date, year: int) -> int:
    start = max(req_start, date(year, 1, 1))
    end = min(req_end, date(year, 12, 31))
    if start > end:
        return 0
    return count_working_days(start, end)


def entitlement_for_year(employee: Employee, year: int) -> int:
    """Pro-rated entitlement for people hired during the year (rounded up)."""
    if employee.hire_date.year < year:
        return employee.annual_leave_days
    if employee.hire_date.year > year:
        return 0
    months = 12 - employee.hire_date.month + 1
    return math.ceil(employee.annual_leave_days * months / 12)


def leave_balance(db: Session, employee: Employee, year: int, exclude_request_id: int | None = None) -> dict:
    rows = db.scalars(
        select(LeaveRequest).where(
            LeaveRequest.employee_id == employee.id,
            LeaveRequest.leave_type == "annual",
            LeaveRequest.status.in_(ACTIVE_LEAVE_STATUSES),
        )
    ).all()
    used = pending = 0
    for r in rows:
        if r.id == exclude_request_id:
            continue
        n = days_in_year(r.start_date, r.end_date, year)
        if r.status == "approved":
            used += n
        else:
            pending += n
    entitlement = entitlement_for_year(employee, year)
    this_year = date.today().year
    if year == this_year:
        carried = employee.carried_over_days
    elif year == this_year + 1:
        # Unused days roll over (Codul Muncii art. 146: to be taken within 18 months).
        carried = max(0, leave_balance(db, employee, this_year, exclude_request_id)["available"])
    else:
        carried = 0
    total = entitlement + carried
    return {
        "year": year,
        "entitlement": entitlement,
        "carried_over": carried,
        "total": total,
        "used": used,
        "pending": pending,
        "available": total - used - pending,
    }


def department_members(db: Session, department_id: int, on_day: date | None = None) -> list[Employee]:
    members = db.scalars(
        select(Employee).where(Employee.department_id == department_id, Employee.status != "archived")
    ).all()
    if on_day is None:
        return list(members)
    return [m for m in members if m.hire_date <= on_day and (m.end_date is None or m.end_date >= on_day)]


def overlapping_requests(
    db: Session, department_id: int, start: date, end: date, exclude_employee_id: int | None = None
) -> list[LeaveRequest]:
    q = (
        select(LeaveRequest)
        .join(Employee, Employee.id == LeaveRequest.employee_id)
        .where(
            Employee.department_id == department_id,
            Employee.status != "archived",
            LeaveRequest.status.in_(ACTIVE_LEAVE_STATUSES),
            LeaveRequest.start_date <= end,
            LeaveRequest.end_date >= start,
        )
        .order_by(LeaveRequest.start_date)
    )
    rows = db.scalars(q).all()
    return [r for r in rows if r.employee_id != exclude_employee_id]


def analyze_leave(
    db: Session,
    employee: Employee,
    leave_type: str,
    start: date,
    end: date,
    exclude_request_id: int | None = None,
    today: date | None = None,
) -> dict:
    today = today or date.today()
    wdays = working_days(start, end)
    n_days = len(wdays)
    checks: list[dict] = []

    # 1. Balance (only annual leave consumes the balance)
    balance = leave_balance(db, employee, start.year, exclude_request_id=exclude_request_id)
    days_this_year = days_in_year(start, end, start.year)
    if leave_type == "annual":
        after = balance["available"] - days_this_year
        balance["after"] = after
        checks.append({"code": "balance", "level": "ok" if after >= 0 else "block",
                       "params": {"available": balance["available"], "requested": days_this_year, "after": after}})
    else:
        balance["after"] = balance["available"]
        checks.append({"code": "balance_not_used", "level": "info", "params": {"type": leave_type}})

    # 2. Type specific limits
    if leave_type == "family" and n_days > FAMILY_EVENT_MAX_DAYS:
        checks.append({"code": "family_limit", "level": "block", "params": {"max": FAMILY_EVENT_MAX_DAYS, "requested": n_days}})
    if leave_type == "sick":
        checks.append({"code": "sick_certificate", "level": "info", "params": {}})

    # 3. Notice period for planned leave
    if leave_type in ("annual", "unpaid") and start >= today:
        notice = count_working_days(today + timedelta(days=1), start - timedelta(days=1)) if start > today else 0
        checks.append({"code": "notice", "level": "ok" if notice >= MIN_NOTICE_WORKING_DAYS else "warn",
                       "params": {"working_days": notice, "min": MIN_NOTICE_WORKING_DAYS}})

    # 4. Overlaps with colleagues in the same department
    others = overlapping_requests(db, employee.department_id, start, end, exclude_employee_id=employee.id)
    overlaps = []
    for r in others:
        o_start, o_end = max(r.start_date, start), min(r.end_date, end)
        overlaps.append({
            "request_id": r.id,
            "employee_id": r.employee_id,
            "name": r.employee.full_name,
            "position": r.employee.position,
            "status": r.status,
            "leave_type": r.leave_type,
            "start": r.start_date.isoformat(),
            "end": r.end_date.isoformat(),
            "overlap_working_days": count_working_days(o_start, o_end),
        })
    overlaps = [o for o in overlaps if o["overlap_working_days"] > 0]
    checks.append({"code": "overlap", "level": "warn" if overlaps else "ok", "params": {"count": len(overlaps)}})

    # 5. Team coverage day by day (pending requests count as absences, to be safe)
    dept = employee.department
    shortage_days = []
    lowest = None
    team_size = len(department_members(db, employee.department_id, start))
    for d in wdays:
        members = department_members(db, employee.department_id, d)
        size = len(members)
        team_size = max(team_size, size)  # people hired during the period count from their first day
        absent_names = [r.employee.full_name for r in others if r.start_date <= d <= r.end_date]
        present = size - len(absent_names) - 1  # minus the requester
        required = max(1, math.ceil(size * dept.min_coverage)) if size > 1 else 0
        ratio = present / size if size else 0
        if lowest is None or present < lowest["present"]:
            lowest = {"date": d.isoformat(), "present": present, "size": size, "ratio": round(ratio, 2)}
        if size > 1 and present < required:
            shortage_days.append({"date": d.isoformat(), "present": present, "required": required, "absent": absent_names})
    coverage = {
        "team_size": team_size,
        "min_coverage": dept.min_coverage,
        "required_present": max(1, math.ceil(team_size * dept.min_coverage)) if team_size > 1 else 0,
        "lowest": lowest,
        "shortage_days": shortage_days,
    }
    checks.append({"code": "coverage", "level": "warn" if shortage_days else "ok",
                   "params": {"days": len(shortage_days), "min_pct": int(dept.min_coverage * 100)}})

    # 6. Is the direct manager away at the same time?
    manager_absent = None
    if employee.manager_id:
        clash = db.scalar(
            select(LeaveRequest).where(
                LeaveRequest.employee_id == employee.manager_id,
                LeaveRequest.status == "approved",
                LeaveRequest.start_date <= end,
                LeaveRequest.end_date >= start,
            )
        )
        if clash:
            manager_absent = clash.employee.full_name
            checks.append({"code": "manager_absent", "level": "warn", "params": {"name": manager_absent}})

    hol = holidays_between(start, end)
    if hol:
        checks.append({"code": "holidays", "level": "info", "params": {"count": len(hol)}})

    levels = {c["level"] for c in checks}
    if "block" in levels:
        recommendation = "reject"
    elif "warn" in levels:
        recommendation = "review"
    else:
        recommendation = "approve"

    return {
        "employee": {"id": employee.id, "name": employee.full_name, "position": employee.position,
                     "department_ro": dept.name_ro, "department_en": dept.name_en,
                     "department_ru": dept.name_ru},
        "leave_type": leave_type,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "working_days": n_days,
        "calendar_days": (end - start).days + 1,
        "holidays": hol,
        "balance": balance,
        "overlaps": overlaps,
        "coverage": coverage,
        "manager_absent": manager_absent,
        "checks": checks,
        "recommendation": recommendation,
        "computed_at": date.today().isoformat(),
    }


def validate_new_request(
    db: Session, employee: Employee, leave_type: str, start: date, end: date, today: date | None = None
) -> list[str]:
    """Hard validation errors (codes). A request with any of these is not saved."""
    today = today or date.today()
    errors: list[str] = []
    if leave_type not in LEAVE_TYPES:
        errors.append("leave.invalid_type")
    if end < start:
        errors.append("leave.end_before_start")
        return errors
    if (end - start).days > 366:
        errors.append("leave.too_long")
    if count_working_days(start, end) == 0:
        errors.append("leave.no_working_days")
    if leave_type in ("annual", "unpaid", "family") and start < today:
        errors.append("leave.start_in_past")
    if leave_type == "sick" and start < today - timedelta(days=30):
        errors.append("leave.sick_too_old")
    if employee.end_date and end > employee.end_date:
        errors.append("leave.after_last_day")
    own = db.scalar(
        select(LeaveRequest).where(
            LeaveRequest.employee_id == employee.id,
            LeaveRequest.status.in_(ACTIVE_LEAVE_STATUSES),
            LeaveRequest.start_date <= end,
            LeaveRequest.end_date >= start,
        )
    )
    if own:
        errors.append("leave.overlaps_own")
    return errors
