"""Database tools available to the HR assistant.

Every tool applies the caller's permissions. The assistant (live model or demo router)
can only see what the logged-in user is allowed to see, and personal identifiers
(CNP, address, phone, personal email) are never returned.
"""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Department, Employee, Equipment, LeaveRequest, Policy, Process, SystemAccess, User
from ..security import CurrentUser, can_view_employee
from ..services.actions import SCHEMAS, LABELS
from ..services.catalog import strip_accents
from ..services.insights import build_insights, coverage_risks, dashboard_stats
from ..services.leave import analyze_leave, leave_balance
from ..services.processes import process_progress

SENSITIVE_TYPES = {"sick", "parental"}  # health / family data: only visible to people who manage the employee

TOOL_DEFINITIONS = [
    {
        "name": "search_employees",
        "description": "Search the company directory by name, position or department. Returns work data only (no personal identifiers). Use it to find who someone is or to list a team.",
        "input_schema": {"type": "object", "properties": {
            "query": {"type": "string", "description": "Part of a name or position. Empty to list everyone."},
            "department": {"type": "string", "description": "Department name or code, optional."},
            "include_archived": {"type": "boolean", "description": "Include former employees."}}, "required": []},
    },
    {
        "name": "get_employee_details",
        "description": "Profile of one employee: role, manager, hire date, status, leave balance, equipment, system access and open HR processes. Only allowed for the user themself, admins, or managers above that employee.",
        "input_schema": {"type": "object", "properties": {
            "employee": {"type": "string", "description": "Employee name or numeric id."}}, "required": ["employee"]},
    },
    {
        "name": "get_leave_balance",
        "description": "Annual leave balance for an employee for a year: entitlement, carried over, used, pending, available.",
        "input_schema": {"type": "object", "properties": {
            "employee": {"type": "string", "description": "Name or id. Omit for the current user."},
            "year": {"type": "integer"}}, "required": []},
    },
    {
        "name": "list_leave_requests",
        "description": "List leave requests the user may see, filtered by status, employee and dates.",
        "input_schema": {"type": "object", "properties": {
            "status": {"type": "string", "enum": ["pending", "approved", "rejected", "cancelled", "all"]},
            "employee": {"type": "string"},
            "from_date": {"type": "string", "description": "YYYY-MM-DD"},
            "to_date": {"type": "string", "description": "YYYY-MM-DD"}}, "required": []},
    },
    {
        "name": "analyze_leave",
        "description": "Run the rule engine on an existing request (request_id) or a hypothetical period: working days, balance, overlaps with colleagues, team coverage per day, recommendation. The recommendation is advisory; managers decide.",
        "input_schema": {"type": "object", "properties": {
            "request_id": {"type": "integer"},
            "employee": {"type": "string", "description": "For a hypothetical period. Omit for the current user."},
            "leave_type": {"type": "string", "enum": ["annual", "sick", "unpaid", "family", "parental"]},
            "start_date": {"type": "string", "description": "YYYY-MM-DD"},
            "end_date": {"type": "string", "description": "YYYY-MM-DD"}}, "required": []},
    },
    {
        "name": "who_is_absent",
        "description": "Who is off (approved or pending leave) in a date range, optionally for one department.",
        "input_schema": {"type": "object", "properties": {
            "start_date": {"type": "string", "description": "YYYY-MM-DD"},
            "end_date": {"type": "string", "description": "YYYY-MM-DD"},
            "department": {"type": "string"}}, "required": ["start_date", "end_date"]},
    },
    {
        "name": "check_schedule_conflicts",
        "description": "Find days where a department falls below its minimum staffing and pairs of overlapping leave requests in a period (default: next 30 days).",
        "input_schema": {"type": "object", "properties": {
            "start_date": {"type": "string"}, "end_date": {"type": "string"}, "department": {"type": "string"}}, "required": []},
    },
    {
        "name": "list_processes",
        "description": "List onboarding or offboarding processes with status and task progress.",
        "input_schema": {"type": "object", "properties": {
            "kind": {"type": "string", "enum": ["onboarding", "offboarding"]},
            "include_completed": {"type": "boolean"}}, "required": ["kind"]},
    },
    {
        "name": "get_process_details",
        "description": "Open tasks, owners, due dates and documents for one onboarding/offboarding process, by id or employee name.",
        "input_schema": {"type": "object", "properties": {
            "process_id": {"type": "integer"}, "employee": {"type": "string"}}, "required": []},
    },
    {
        "name": "search_policies",
        "description": "Search the company HR policies (leave, sick leave, remote work, probation, notice periods, equipment, data protection, family events).",
        "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    },
    {
        "name": "get_hr_overview",
        "description": "Company-wide HR figures and the rule-based risk insights shown on the dashboard. Admins and managers only.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
]

TOOL_DEFINITIONS += [{"name": "prepare_" + kind,
    "description": labels[1] + ". Prepare an expiring preview ONLY; user must confirm it in the UI. Ask for missing fields.",
    "input_schema": schema.model_json_schema()} for kind, schema in SCHEMAS.items() for labels in [LABELS[kind]]]
TOOL_DEFINITIONS += [
    {"name": "get_action_context", "description": "Department and manager IDs available for new-hire forms.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "find_leave_alternatives", "description": "Find up to three conflict-free periods near the requested date for your own leave.",
     "input_schema": {"type": "object", "properties": {"start_date": {"type": "string"},
                       "working_days_count": {"type": "integer", "minimum": 1, "maximum": 20}},
                      "required": ["start_date", "working_days_count"]}},
]


class ToolError(Exception):
    pass


def _d(value: str | None, default: date) -> date:
    if not value:
        return default
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ToolError(f"Invalid date: {value}. Use YYYY-MM-DD.") from exc


class Toolbox:
    def __init__(self, db: Session, actor: CurrentUser, lang: str):
        self.db, self.actor, self.lang = db, actor, lang
        self.proposals = []

    def get_action_context(self):
        from ..security import manages
        if self.actor.role not in ("admin", "manager"):
            raise ToolError("Not permitted")
        return {"departments": [{"id": d.id, "name": getattr(d, f"name_{self.lang}")}
                                  for d in self.db.scalars(select(Department))],
                "managers": [{"id": e.id, "name": e.full_name} for e in self.db.scalars(
                    select(Employee).join(User, User.employee_id == Employee.id).where(Employee.status != "archived",
                        User.role == "manager", User.is_active.is_(True))) if self.actor.role == "admin"
                    or e.id == self.actor.employee_id or manages(self.db, self.actor, e)]}

    def find_leave_alternatives(self, start_date: str, working_days_count: int):
        from ..services.workdays import add_working_days, count_working_days
        emp = self.actor.employee
        if not emp or not 1 <= working_days_count <= 20:
            raise ToolError("Invalid request")
        start = max(_d(start_date, date.today()), date.today())
        results = []
        for offset in range(61):
            first = start + timedelta(days=offset)
            if count_working_days(first, first) == 0:
                continue
            last = add_working_days(first, working_days_count - 1)
            from ..services.leave import validate_new_request
            if validate_new_request(self.db, emp, "annual", first, last):
                continue
            analysis = analyze_leave(self.db, emp, "annual", first, last)
            if analysis["recommendation"] == "approve":
                results.append({"start_date": str(first), "end_date": str(last), "working_days": analysis["working_days"]})
                if len(results) == 3:
                    break
        return results

    # ---------------------------------------------------------- helpers

    def dept_name(self, dept: Department) -> str:
        return getattr(dept, f"name_{self.lang}")

    def find_employee(self, ref: str | int | None, include_archived: bool = False) -> Employee:
        if ref in (None, ""):
            if not self.actor.employee:
                raise ToolError("The current user has no employee profile.")
            return self.actor.employee
        if isinstance(ref, int) or str(ref).isdigit():
            emp = self.db.get(Employee, int(ref))
            if emp:
                return emp
        needle = strip_accents(str(ref)).strip()
        candidates = list(self.db.scalars(select(Employee)))
        if not include_archived:
            active = [e for e in candidates if e.status != "archived"]
            candidates = active + [e for e in candidates if e.status == "archived"]
        for e in candidates:
            if strip_accents(e.full_name) == needle:
                return e
        for e in candidates:
            full = strip_accents(e.full_name)
            if needle in full or all(part in full.split() for part in needle.split()):
                return e
        raise ToolError(f"No employee matches '{ref}'.")

    def find_department(self, ref: str | None) -> Department | None:
        if not ref:
            return None
        needle = strip_accents(ref)
        for d in self.db.scalars(select(Department)):
            names = [strip_accents(n) for n in (d.name_ro, d.name_en, d.name_ru)]
            if needle == strip_accents(d.code) or any(needle in n for n in names):
                return d
        raise ToolError(f"No department matches '{ref}'.")

    def can_see_details(self, emp: Employee) -> bool:
        return can_view_employee(self.db, self.actor, emp)

    def leave_visible_type(self, r: LeaveRequest) -> str:
        if r.leave_type in SENSITIVE_TYPES and not self.can_see_details(r.employee):
            return "absence"
        return r.leave_type

    def visible_requests(self, rows):
        if self.actor.role == "admin":
            return rows
        return [r for r in rows if self.can_see_details(r.employee)]

    # ---------------------------------------------------------- tools

    def search_employees(self, query: str = "", department: str | None = None, include_archived: bool = False):
        q = select(Employee)
        if not include_archived:
            q = q.where(Employee.status != "archived")
        dept = self.find_department(department)
        if dept:
            q = q.where(Employee.department_id == dept.id)
        rows = list(self.db.scalars(q.order_by(Employee.last_name)))
        if query:
            n = strip_accents(query)
            rows = [e for e in rows if n in strip_accents(e.full_name) or n in strip_accents(e.position)]
        return {"count": len(rows), "employees": [{
            "id": e.id, "name": e.full_name, "position": e.position, "department": self.dept_name(e.department),
            "manager": e.manager.full_name if e.manager else None, "status": e.status, "work_email": e.email,
            "hire_date": e.hire_date.isoformat()} for e in rows[:40]]}

    def get_employee_details(self, employee: str):
        emp = self.find_employee(employee, include_archived=True)
        base = {"id": emp.id, "name": emp.full_name, "position": emp.position, "department": self.dept_name(emp.department),
                "manager": emp.manager.full_name if emp.manager else None, "status": emp.status, "work_email": emp.email}
        if not self.can_see_details(emp):
            return {**base, "note": "Only directory data is available to this user for this employee."}
        year = date.today().year
        procs = self.db.scalars(select(Process).where(Process.employee_id == emp.id)).all()
        return {**base,
                "hire_date": emp.hire_date.isoformat(), "last_day": emp.end_date.isoformat() if emp.end_date else None,
                "work_mode": emp.work_mode, "contract_type": emp.contract_type,
                "leave_balance": leave_balance(self.db, emp, year),
                "responsibilities": emp.responsibilities,
                "equipment": [{"name": e.name, "serial": e.serial, "status": e.status}
                              for e in self.db.scalars(select(Equipment).where(Equipment.employee_id == emp.id))],
                "system_access": [{"system": a.system, "status": a.status}
                                  for a in self.db.scalars(select(SystemAccess).where(SystemAccess.employee_id == emp.id))],
                "processes": [{"id": p.id, "kind": p.kind, "status": p.status, "date": p.key_date.isoformat(),
                               **process_progress(p)} for p in procs]}

    def get_leave_balance(self, employee: str | None = None, year: int | None = None):
        emp = self.find_employee(employee)
        if not self.can_see_details(emp):
            raise ToolError("Not permitted: this user cannot see that employee's leave balance.")
        return {"employee": emp.full_name, **leave_balance(self.db, emp, year or date.today().year)}

    def list_leave_requests(self, status: str = "all", employee: str | None = None, from_date: str | None = None,
                            to_date: str | None = None):
        q = select(LeaveRequest).join(Employee).order_by(LeaveRequest.start_date)
        if status and status != "all":
            q = q.where(LeaveRequest.status == status)
        if employee:
            q = q.where(LeaveRequest.employee_id == self.find_employee(employee).id)
        if from_date:
            q = q.where(LeaveRequest.end_date >= _d(from_date, date.today()))
        if to_date:
            q = q.where(LeaveRequest.start_date <= _d(to_date, date.today()))
        if self.actor.role == "employee":
            q = q.where(LeaveRequest.employee_id == self.actor.employee_id)
        rows = self.visible_requests(list(self.db.scalars(q)))
        return {"count": len(rows), "requests": [{
            "id": r.id, "employee": r.employee.full_name, "type": r.leave_type, "status": r.status,
            "start": r.start_date.isoformat(), "end": r.end_date.isoformat(), "working_days": r.working_days,
            "comment": r.comment, "decision_comment": r.decision_comment} for r in rows[:50]]}

    def analyze_leave(self, request_id: int | None = None, employee: str | None = None, leave_type: str = "annual",
                      start_date: str | None = None, end_date: str | None = None):
        if request_id:
            r = self.db.get(LeaveRequest, request_id)
            if not r:
                raise ToolError(f"Leave request {request_id} not found.")
            if not (self.actor.role == "admin" or self.can_see_details(r.employee)):
                raise ToolError("Not permitted to analyse this request.")
            a = analyze_leave(self.db, r.employee, r.leave_type, r.start_date, r.end_date, exclude_request_id=r.id)
            a["request_status"] = r.status
            return a
        emp = self.find_employee(employee)
        if not self.can_see_details(emp):
            raise ToolError("Not permitted to analyse leave for that employee.")
        start = _d(start_date, date.today())
        end = _d(end_date, start)
        if end < start:
            raise ToolError("end_date is before start_date.")
        return analyze_leave(self.db, emp, leave_type, start, end)

    def who_is_absent(self, start_date: str, end_date: str, department: str | None = None):
        start, end = _d(start_date, date.today()), _d(end_date, date.today())
        q = select(LeaveRequest).join(Employee).where(
            LeaveRequest.status.in_(("approved", "pending")), LeaveRequest.start_date <= end,
            LeaveRequest.end_date >= start, Employee.status != "archived").order_by(LeaveRequest.start_date)
        dept = self.find_department(department)
        if dept:
            q = q.where(Employee.department_id == dept.id)
        rows = list(self.db.scalars(q))
        return {"period": [start.isoformat(), end.isoformat()], "absences": [{
            "employee": r.employee.full_name, "department": self.dept_name(r.employee.department),
            "type": self.leave_visible_type(r), "status": r.status,
            "start": r.start_date.isoformat(), "end": r.end_date.isoformat()} for r in rows]}

    def check_schedule_conflicts(self, start_date: str | None = None, end_date: str | None = None, department: str | None = None):
        start = _d(start_date, date.today())
        end = _d(end_date, start + timedelta(days=30))
        dept = self.find_department(department)
        risks = [r for r in coverage_risks(self.db, start, (end - start).days) if not dept or r["department"].id == dept.id]
        q = select(LeaveRequest).join(Employee).where(LeaveRequest.status.in_(("approved", "pending")),
                                                      LeaveRequest.start_date <= end, LeaveRequest.end_date >= start,
                                                      Employee.status != "archived")
        rows = list(self.db.scalars(q))
        pairs = []
        for i, a in enumerate(rows):
            for b in rows[i + 1:]:
                if a.employee.department_id != b.employee.department_id:
                    continue
                if dept and a.employee.department_id != dept.id:
                    continue
                if a.start_date <= b.end_date and b.start_date <= a.end_date:
                    pairs.append({"department": self.dept_name(a.employee.department),
                                  "a": f"{a.employee.full_name} {a.start_date}..{a.end_date} ({a.status})",
                                  "b": f"{b.employee.full_name} {b.start_date}..{b.end_date} ({b.status})",
                                  "overlap": [max(a.start_date, b.start_date).isoformat(), min(a.end_date, b.end_date).isoformat()]})
        return {"period": [start.isoformat(), end.isoformat()],
                "understaffed": [{"department": self.dept_name(r["department"]),
                                  "min_coverage_pct": int(r["department"].min_coverage * 100),
                                  "days": [d.isoformat() for d in r["days"]]} for r in risks],
                "overlapping_requests": pairs}

    def list_processes(self, kind: str, include_completed: bool = False):
        q = select(Process).where(Process.kind == kind).order_by(Process.key_date)
        if not include_completed:
            q = q.where(Process.status.in_(("pending_approval", "in_progress", "awaiting_confirmation")))
        rows = [p for p in self.db.scalars(q) if self.actor.role == "admin" or self.can_see_details(p.employee)]
        return {"processes": [{"id": p.id, "employee": p.employee.full_name, "position": p.employee.position,
                               "status": p.status, "key_date": p.key_date.isoformat(), **process_progress(p)} for p in rows]}

    def get_process_details(self, process_id: int | None = None, employee: str | None = None):
        if process_id:
            p = self.db.get(Process, process_id)
        else:
            emp = self.find_employee(employee, include_archived=True)
            p = self.db.scalar(select(Process).where(Process.employee_id == emp.id).order_by(Process.id.desc()))
        if not p:
            raise ToolError("No matching process.")
        if not (self.actor.role == "admin" or self.can_see_details(p.employee)):
            raise ToolError("Not permitted to see this process.")
        return {"id": p.id, "kind": p.kind, "employee": p.employee.full_name, "status": p.status,
                "key_date": p.key_date.isoformat(), **process_progress(p),
                "open_tasks": [{"title": getattr(t, f"title_{self.lang}"), "owner": t.assignee_type,
                                "assignee": t.assignee.full_name if t.assignee else None,
                                "due": t.due_date.isoformat() if t.due_date else None}
                               for t in p.tasks if t.status == "todo"],
                "documents": [{"title": getattr(d, f"title_{self.lang}"), "kind": d.kind, "status": d.status}
                              for d in p.documents]}

    def search_policies(self, query: str):
        from ..services.knowledge import retrieve
        sources = retrieve(self.db, query, self.actor.role, limit=3)
        if sources:
            self.sources = list({s["id"]: s for s in getattr(self, "sources", []) + sources}.values())
            return {"policies": [{"code": s["id"], "title": f"{s['title']} · v{s['version']} · §{s['section']} [{s['id']}]",
                                   "text": s["text"]} for s in sources]}
        words = [w for w in strip_accents(query).replace("?", " ").split() if len(w) > 2]
        scored = []
        for p in self.db.scalars(select(Policy)):
            hay = strip_accents(" ".join([p.keywords, p.title_ro, p.title_en, p.title_ru, p.content_ro, p.content_en, p.content_ru]))
            score = sum(3 if w in strip_accents(p.keywords) else 1 for w in words if w in hay)
            if score:
                scored.append((score, p))
        scored.sort(key=lambda x: -x[0])
        if not scored:
            return {"policies": [], "note": "No policy matched."}
        return {"policies": [{"code": p.code, "title": getattr(p, f"title_{self.lang}"),
                              "text": getattr(p, f"content_{self.lang}")} for _, p in scored[:2]]}

    def get_hr_overview(self):
        if self.actor.role == "employee":
            raise ToolError("Not permitted: company-wide figures are available to admins and managers.")
        stats = dashboard_stats(self.db)
        return {"kpis": stats["kpis"], "departments": stats["departments"], "automation": stats["automation"],
                "leave_decisions": stats["leave_decisions"],
                "insights": [i[f"text_{self.lang}"] for i in build_insights(self.db)]}

    def run(self, name: str, args: dict):
        fn = getattr(self, name, None)
        if name not in {t["name"] for t in TOOL_DEFINITIONS} or fn is None:
            raise ToolError(f"Unknown tool {name}")
        return fn(**args)

