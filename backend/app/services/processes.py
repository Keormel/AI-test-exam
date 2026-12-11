"""Onboarding and offboarding automation.

Rule of thumb used throughout:
  executor="auto"  - the system did it, right now, in the database
  executor="ai"    - the AI module produced a draft that a person should review
  executor="human" - a person must do it; the system only tracks it
"""

import asyncio
import json
import math
import random
import secrets
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..activity import approver_user_ids, log_action, notify, user_for_employee, users_with_role
from ..ai import generators as gen
from ..models import Department, Document, Employee, Equipment, LeaveRequest, Process, SystemAccess, Task, User, now
from ..security import CurrentUser, hash_password
from . import catalog, documents
from .leave import days_in_year, entitlement_for_year
from .workdays import add_working_days, count_working_days

ASSIGNEE_TASK_ROLES = ("manager", "buddy", "employee")


class ProcessError(Exception):
    def __init__(self, code: str, status: int = 409):
        super().__init__(code)
        self.code = code
        self.status = status


def _serial(prefix: str) -> str:
    return f"NV-{prefix}-{random.randint(1000, 9999)}"


def _work_email(db: Session, first: str, last: str) -> str:
    base = f"{catalog.slug(first)}.{catalog.slug(last)}"
    candidate = f"{base}@nordvia.demo"
    n = 2
    while db.scalar(select(Employee.id).where(Employee.email == candidate)):
        candidate = f"{base}{n}@nordvia.demo"
        n += 1
    return candidate


LANGS = ("ro", "en", "ru")


def offboarding_facts(employee, manager_name, handover_name, last_day, days_left, reason, tenure, notes) -> dict:
    return {
        "name": employee.full_name, "first_name": employee.first_name, "position": employee.position,
        "department": {lg: getattr(employee.department, f"name_{lg}") for lg in LANGS},
        "manager": manager_name, "handover_to": handover_name, "last_day_iso": last_day.isoformat(), "days_left": days_left,
        "reason_code": reason, "tenure_years": tenure, "responsibilities": employee.responsibilities, "notes from HR": notes or "-",
    }


def localize_facts(neutral: dict, lang: str) -> dict:
    """Turns language-neutral process facts into the facts a generator expects for one language."""
    f = {k: v for k, v in neutral.items() if not k.startswith("_") and k not in ("department", "start_date_iso", "last_day_iso", "reason_code")}
    f["department"] = neutral["department"][lang]
    if "start_date_iso" in neutral:
        f["start_date"] = gen.fmt_date(neutral["start_date_iso"], lang)
        f["work_mode"] = gen.WORK_MODE[lang][neutral["work_mode_code"]]
        f["documents"] = [d[LANGS.index(lang) + 1] for d in catalog.REQUIRED_DOCUMENTS]
    if "last_day_iso" in neutral:
        f["last_day"] = gen.fmt_date(neutral["last_day_iso"], lang)
        f["reason"] = gen.REASON_LABEL[lang].get(neutral["reason_code"], neutral["reason_code"])
    return f


def localized_ai_texts(p: Process, lang: str) -> dict:
    """Demo (template) texts rebuilt in the viewer's language. Live AI texts and edited drafts are returned as written."""
    if p.ai_mode != "demo" or not p.ai_facts_json:
        return {}
    neutral = json.loads(p.ai_facts_json)
    f = localize_facts(neutral, lang)
    if p.kind == "onboarding":
        out = {"ai_plan": gen.onboarding_plan_template(f, lang)}
        if not neutral.get("_welcome_edited"):
            out["welcome_email"] = gen.welcome_email_template(f, lang)
        return out
    return {"ai_plan": gen.handover_plan_template(f, lang), "exit_questions": gen.exit_questions_template(f, lang)}


class TaskBuilder:
    def __init__(self, process: Process):
        self.process = process
        self.order = 0

    def add(self, phase, title_ro, title_en, title_ru, executor, assignee_type, *, assignee_id=None, due=None,
            done=False, detail=None, link_type=None, link_id=None) -> Task:
        self.order += 1
        task = Task(
            phase=phase, title_ro=title_ro, title_en=title_en, title_ru=title_ru, executor=executor, assignee_type=assignee_type,
            assignee_employee_id=assignee_id, due_date=due, detail=detail, link_type=link_type, link_id=link_id,
            status="done" if done else "todo", completed_at=now() if done else None,
            completed_by="Relevo" if done else None, sort_order=self.order,
        )
        self.process.tasks.append(task)
        return task


# ================================================================ onboarding


async def create_onboarding(db: Session, actor: CurrentUser, data, lang: str) -> Process:
    dept = db.get(Department, data.department_id)
    manager = db.get(Employee, data.manager_id)
    buddy = db.get(Employee, data.buddy_id) if data.buddy_id else None
    if not dept:
        raise ProcessError("onboarding.invalid_department", 422)
    if not manager or manager.status == "archived":
        raise ProcessError("onboarding.invalid_manager", 422)
    if data.buddy_id and (not buddy or buddy.status == "archived"):
        raise ProcessError("onboarding.invalid_buddy", 422)
    if db.scalar(select(Employee.id).where(Employee.personal_email == data.personal_email)):
        raise ProcessError("onboarding.duplicate_email", 422)

    track = catalog.DEPARTMENT_TRACK.get(dept.code, "general")
    employee = Employee(
        first_name=data.first_name.strip(), last_name=data.last_name.strip(),
        email=_work_email(db, data.first_name, data.last_name), personal_email=data.personal_email,
        phone=data.phone, personal_id=data.personal_id, position=data.position.strip(), track=track,
        department_id=dept.id, manager_id=manager.id, hire_date=data.start_date, status="onboarding",
        work_mode=data.work_mode, contract_type=data.contract_type, annual_leave_days=data.annual_leave_days,
        avatar_hue=random.randint(0, 359),
    )
    db.add(employee)
    db.flush()

    # Account is created now but stays inactive until the manager confirms the hire.
    user = User(email=employee.email, password_hash=hash_password(secrets.token_urlsafe(12)), role="employee",
                employee_id=employee.id, is_active=False)
    db.add(user)

    equipment = [Equipment(employee_id=employee.id, kind=k, name=n, serial=_serial(k[:2].upper()), status="pending")
                 for k, n in catalog.equipment_for(track, data.work_mode)]
    access = [SystemAccess(employee_id=employee.id, system=s, status="pending") for s in catalog.systems_for(track)]
    db.add_all(equipment + access)
    db.flush()

    process = Process(kind="onboarding", employee_id=employee.id, status="pending_approval", key_date=data.start_date,
                      buddy_id=buddy.id if buddy else None, notes=data.notes, created_by_id=actor.id)
    db.add(process)

    # ---- AI drafts (run in parallel; each falls back to a labelled template)
    probation = catalog.probation_days(track)
    neutral = {
        "name": employee.full_name, "first_name": employee.first_name, "position": employee.position,
        "department": {lg: getattr(dept, f"name_{lg}") for lg in LANGS}, "manager": manager.full_name,
        "buddy": buddy.full_name if buddy else None, "start_date_iso": data.start_date.isoformat(),
        "work_mode_code": data.work_mode, "contract_type": data.contract_type, "track": track, "probation_days": probation,
        "systems": [a.system for a in access], "equipment": [e.name for e in equipment],
        "notes from HR": data.notes or "-",
    }
    facts = localize_facts(neutral, lang)
    plan, email, jd = await asyncio.gather(
        gen.onboarding_plan(facts, lang), gen.welcome_email(facts, lang), gen.job_description(facts, lang)
    )
    ai_mode = "live" if "live" in (plan.mode, email.mode, jd.mode) else "demo"
    process.ai_plan = plan.text
    process.welcome_email = email.text
    process.ai_mode = ai_mode
    process.ai_facts_json = json.dumps(neutral, ensure_ascii=False) if ai_mode == "demo" else None
    ai_tag = "ai_live" if ai_mode == "live" else "ai_demo"

    # ---- Documents
    for code, ro, en, ru in catalog.REQUIRED_DOCUMENTS:
        process.documents.append(Document(kind="required", code=code, title_ro=ro, title_en=en, title_ru=ru, status="pending"))
    process.documents.append(Document(kind="draft", code="welcome_email", title_ro="Scrisoare de bun venit",
                                      title_en="Welcome email", title_ru="Приветственное письмо", status="draft",
                                      content=email.text, generated_by=ai_tag))
    process.documents.append(Document(kind="draft", code="job_description", title_ro="Fișa postului",
                                      title_en="Job description", title_ru="Должностная инструкция", status="draft",
                                      content=jd.text, generated_by=ai_tag))
    # Legal drafts stay in Romanian whatever the interface language: they are filed with Romanian authorities.
    process.documents.append(Document(kind="draft", code="nda", title_ro="Acord de confidențialitate (NDA)",
                                      title_en="Confidentiality agreement (NDA)", title_ru="Соглашение о конфиденциальности (NDA)",
                                      status="draft", content=documents.nda(employee, data.start_date), generated_by="template"))
    process.documents.append(Document(kind="draft", code="contract_data", title_ro="Fișă de date pentru CIM",
                                      title_en="Employment contract data sheet", title_ru="Анкета для трудового договора",
                                      status="draft",
                                      content=documents.contract_datasheet(employee, dept, manager.full_name, data.start_date, probation),
                                      generated_by="template"))

    # ---- Checklist
    s = data.start_date
    tb = TaskBuilder(process)
    tb.add("before_start", "Profil de angajat creat în sistem", "Employee profile created", "Профиль сотрудника создан в системе",
           "auto", "system", done=True)
    tb.add("before_start", "Cont Relevo creat (se activează la confirmarea angajării)",
           "Relevo account created (activated when the hire is confirmed)",
           "Учётная запись Relevo создана (активируется после подтверждения найма)", "auto", "system", done=True)
    tb.add("before_start", f"Checklist generat pentru rolul {employee.position}", f"Checklist generated for the {employee.position} role",
           f"Чек-лист сформирован для роли {employee.position}", "auto", "system", done=True)
    tb.add("before_start", "Plan de adaptare personalizat generat", "Personalised adaptation plan generated",
           "Персональный план адаптации подготовлен", "ai", "system", done=True)
    tb.add("before_start", "Drafturi generate: scrisoare de bun venit, fișa postului", "Drafts generated: welcome email, job description",
           "Черновики подготовлены: приветственное письмо, должностная инструкция", "ai", "system", done=True)
    tb.add("before_start", "Lista documentelor necesare creată; NDA și fișa CIM completate din șablon",
           "Required documents list created; NDA and contract sheet filled from templates",
           "Список документов создан; NDA и анкета для договора заполнены по шаблону", "auto", "system", done=True)
    tb.add("before_start", f"{len(equipment)} echipamente și {len(access)} conturi planificate pentru IT",
           f"{len(equipment)} equipment items and {len(access)} accounts queued for IT",
           f"Для IT запланировано: оборудование ({len(equipment)}), учётные записи ({len(access)})", "auto", "system", done=True)
    tb.add("before_start", "Revizuiește și trimite scrisoarea de bun venit", "Review and send the welcome email",
           "Проверить и отправить приветственное письмо",
           "human", "manager", assignee_id=manager.id, due=s - timedelta(days=5), link_type="document")
    tb.add("before_start", "Colectează documentele de angajare", "Collect the hiring documents", "Собрать документы для приёма на работу",
           "human", "hr", due=s - timedelta(days=3))
    tb.add("before_start", "Semnează CIM și transmite în REVISAL", "Sign the employment contract and file it in REVISAL",
           "Подписать трудовой договор и внести его в REVISAL", "human", "hr", due=s - timedelta(days=1))
    for e in equipment:
        tb.add("before_start", f"Pregătește echipamentul: {e.name}", f"Prepare equipment: {e.name}", f"Подготовить оборудование: {e.name}",
               "human", "it", due=s - timedelta(days=2), detail=e.serial, link_type="equipment", link_id=e.id)
    for a in access:
        tb.add("before_start", f"Creează contul: {a.system}", f"Create account: {a.system}", f"Создать учётную запись: {a.system}",
               "human", "it", due=s - timedelta(days=1), link_type="access", link_id=a.id)

    tb.add("day_one", "Întâlnire de bun venit și obiectivele rolului", "Welcome meeting and role goals",
           "Приветственная встреча и цели роли", "human", "manager", assignee_id=manager.id, due=s)
    tb.add("day_one", "Instructaj SSM și PSI", "Health, safety and fire induction", "Инструктаж по охране труда и пожарной безопасности",
           "human", "hr", due=s)
    if data.work_mode == "remote":
        tb.add("day_one", "Prezentarea echipei (sesiune video)", "Team introduction (video call)", "Знакомство с командой (видеозвонок)",
               "human", "buddy", assignee_id=buddy.id if buddy else manager.id, due=s)
    else:
        tb.add("day_one", "Turul biroului și prezentarea echipei", "Office tour and team introduction", "Экскурсия по офису и знакомство с командой",
               "human", "buddy", assignee_id=buddy.id if buddy else manager.id, due=s)
    tb.add("day_one", "Citește regulamentul intern și politicile companiei", "Read the internal rules and company policies",
           "Прочитать внутренний регламент и политики компании", "human", "employee", assignee_id=employee.id,
           due=add_working_days(s, 2))

    for ro, en, ru, who in catalog.TRACK_FIRST_WEEK.get(track, catalog.TRACK_FIRST_WEEK["general"]):
        assignee = {"employee": employee.id, "manager": manager.id, "buddy": buddy.id if buddy else manager.id}[who]
        tb.add("first_week", ro, en, ru, "human", who if (who != "buddy" or buddy) else "manager", assignee_id=assignee,
               due=add_working_days(s, 4))
    tb.add("first_week", "Stabilește obiectivele perioadei de probă", "Set the probation goals", "Поставить цели на испытательный срок",
           "human", "manager", assignee_id=manager.id, due=add_working_days(s, 4))
    tb.add("first_month", "Evaluare la 30 de zile", "30 day review", "Оценка через 30 дней", "human", "manager", assignee_id=manager.id,
           due=s + timedelta(days=30))
    tb.add("first_month", "Completează chestionarul de feedback onboarding", "Fill in the onboarding feedback survey",
           "Заполнить анкету обратной связи по онбордингу", "human", "employee", assignee_id=employee.id, due=s + timedelta(days=30))

    db.flush()
    log_action(db, actor, "onboarding.created", "process", process.id, employee=employee.full_name,
               position=employee.position, start=data.start_date.isoformat(), ai=ai_mode)
    notify(db, approver_user_ids(db, employee),
           (f"Confirmă angajarea: {employee.full_name}", f"Confirm the hire: {employee.full_name}",
            f"Подтвердите найм: {employee.full_name}"),
           (f"{employee.position}, începe pe {gen.fmt_date(s, 'ro')}", f"{employee.position}, starts on {gen.fmt_date(s, 'en')}",
            f"{employee.position}, выходит {gen.fmt_date(s, 'ru')}"),
           f"/onboarding/{process.id}", skip_user_id=actor.id)
    return process


def approve_onboarding(db: Session, actor: CurrentUser, process: Process) -> None:
    if process.kind != "onboarding" or process.status != "pending_approval":
        raise ProcessError("process.invalid_state")
    process.status = "in_progress"
    process.approved_by_id = actor.id
    process.approved_at = now()
    from .automation import on_hire_approved
    on_hire_approved(db, process)
    user = db.scalar(select(User).where(User.employee_id == process.employee_id))
    if user:
        user.is_active = True
    emp = process.employee
    log_action(db, actor, "onboarding.approved", "process", process.id, employee=emp.full_name)
    recipients = set(users_with_role(db, "admin"))
    for t in process.tasks:
        uid = user_for_employee(db, t.assignee_employee_id)
        if uid and t.status == "todo":
            recipients.add(uid)
    notify(db, recipients, (f"Angajare confirmată: {emp.full_name}", f"Hire confirmed: {emp.full_name}", f"Найм подтверждён: {emp.full_name}"),
           ("Sarcinile de onboarding sunt active.", "Onboarding tasks are now active.", "Задачи онбординга активны."),
           f"/onboarding/{process.id}", skip_user_id=actor.id)


# ================================================================ offboarding


def _unused_leave(db: Session, employee: Employee, last_day: date) -> int:
    year = last_day.year
    entitlement = entitlement_for_year(employee, year)
    prorated = math.floor(entitlement * last_day.month / 12)
    carried = employee.carried_over_days if year == date.today().year else 0
    used = 0
    for r in db.scalars(select(LeaveRequest).where(LeaveRequest.employee_id == employee.id,
                                                   LeaveRequest.leave_type == "annual",
                                                   LeaveRequest.status == "approved")):
        used += days_in_year(r.start_date, min(r.end_date, last_day), year) if r.start_date <= last_day else 0
    return max(0, prorated + carried - used)


async def create_offboarding(db: Session, actor: CurrentUser, data, lang: str) -> Process:
    employee = db.get(Employee, data.employee_id)
    if not employee or employee.status == "archived":
        raise ProcessError("offboarding.invalid_employee", 422)
    active = db.scalar(select(Process.id).where(Process.employee_id == employee.id, Process.kind == "offboarding",
                                                Process.status.in_(("in_progress", "awaiting_confirmation"))))
    if active:
        raise ProcessError("offboarding.already_open")
    if data.last_day < date.today():
        raise ProcessError("offboarding.last_day_past", 422)
    handover = db.get(Employee, data.handover_to_id) if data.handover_to_id else None
    if data.handover_to_id and (not handover or handover.id == employee.id or handover.status in ("archived", "offboarding")):
        raise ProcessError("offboarding.invalid_handover", 422)
    if employee.id == actor.employee_id:
        raise ProcessError("offboarding.self", 403)

    manager = employee.manager
    receiver = handover or manager
    employee.status = "offboarding"
    employee.end_date = data.last_day
    process = Process(kind="offboarding", employee_id=employee.id, status="in_progress", key_date=data.last_day,
                      reason=data.reason, notes=data.notes, handover_to_id=receiver.id if receiver else None,
                      created_by_id=actor.id)
    db.add(process)

    # ---- Automatic actions, executed right now
    cancelled = trimmed = 0
    for r in db.scalars(select(LeaveRequest).where(LeaveRequest.employee_id == employee.id,
                                                   LeaveRequest.status.in_(("pending", "approved")),
                                                   LeaveRequest.end_date > data.last_day)):
        if r.start_date > data.last_day:
            r.status = "cancelled"
            r.decision_comment = "Anulat automat: data de început este după ultima zi de lucru."
            cancelled += 1
        else:
            r.end_date = data.last_day
            r.working_days = count_working_days(r.start_date, r.end_date)
            trimmed += 1
    db.flush()
    from .automation import on_leave_change
    for changed_leave in db.scalars(select(LeaveRequest).where(LeaveRequest.employee_id == employee.id)):
        if changed_leave.end_date >= data.last_day or changed_leave.status == "cancelled":
            on_leave_change(db, changed_leave)
    unused = _unused_leave(db, employee, data.last_day)
    process.unused_leave_days = unused

    reassigned = 0
    open_work = []
    if receiver:
        for t in db.scalars(select(Task).join(Process).where(Task.assignee_employee_id == employee.id, Task.status == "todo",
                                                             Process.employee_id != employee.id)):
            open_work.append({"task_id": t.id, "title": t.title_en, "due_date": str(t.due_date), "process_id": t.process_id})
            t.assignee_employee_id = receiver.id
            reassigned += 1

    equipment = list(db.scalars(select(Equipment).where(Equipment.employee_id == employee.id, Equipment.status == "assigned")))
    access = list(db.scalars(select(SystemAccess).where(SystemAccess.employee_id == employee.id, SystemAccess.status == "active")))

    # ---- AI drafts
    tenure = max(0, (data.last_day - employee.hire_date).days // 365)
    neutral = offboarding_facts(employee, manager.full_name if manager else "-", receiver.full_name if receiver else None,
                                data.last_day, count_working_days(date.today(), data.last_day), data.reason, tenure, data.notes)
    neutral["open_work"] = open_work[:50]
    neutral["documents_to_review"] = [{"title": d.title_en, "status": d.status} for d in db.scalars(
        select(Document).join(Process).where(Process.employee_id == employee.id,
            Document.status.in_(("pending", "draft"))).limit(50))]
    facts = localize_facts(neutral, lang)
    plan, (questions, q_result) = await asyncio.gather(gen.handover_plan(facts, lang), gen.exit_questions(facts, lang))
    ai_mode = "live" if "live" in (plan.mode, q_result.mode) else "demo"
    process.ai_plan = plan.text
    process.exit_questions_json = json.dumps(questions, ensure_ascii=False)
    process.ai_mode = ai_mode
    process.ai_facts_json = json.dumps(neutral, ensure_ascii=False) if ai_mode == "demo" else None

    # ---- Document drafts from templates
    number = 100 + (db.scalar(select(Process.id).order_by(Process.id.desc())) or 0)
    process.documents.append(Document(kind="draft", code="termination", title_ro="Decizie de încetare a CIM",
                                      title_en="Employment termination decision", title_ru="Приказ о прекращении трудового договора",
                                      status="draft", generated_by="template",
                                      content=documents.termination_decision(employee, data.last_day, data.reason, number)))
    process.documents.append(Document(kind="draft", code="handover_protocol", title_ro="Proces-verbal de predare-primire",
                                      title_en="Handover protocol", title_ru="Акт приёма-передачи", status="draft", generated_by="template",
                                      content=documents.handover_protocol(employee, equipment, receiver.full_name if receiver else "-", data.last_day)))
    process.documents.append(Document(kind="draft", code="certificate", title_ro="Adeverință de vechime",
                                      title_en="Employment certificate", title_ru="Справка о стаже", status="draft", generated_by="template",
                                      content=documents.service_certificate(employee, data.last_day)))
    process.documents.append(Document(kind="draft", code="handover_plan", title_ro="Plan de predare",
                                      title_en="Handover plan", title_ru="План передачи дел", status="draft", content=plan.text,
                                      generated_by="ai_live" if plan.mode == "live" else "ai_demo"))

    # ---- Checklist
    L = data.last_day
    to_name = receiver.full_name if receiver else "-"
    tb = TaskBuilder(process)
    tb.add("documents", f"Plecare înregistrată; ultima zi de lucru: {gen.fmt_date(L, 'ro')}",
           f"Departure registered; last working day: {gen.fmt_date(L, 'en')}",
           f"Увольнение зарегистрировано; последний рабочий день: {gen.fmt_date(L, 'ru')}", "auto", "system", done=True)
    tb.add("documents", f"Cereri de concediu ajustate automat: {cancelled} anulate, {trimmed} scurtate",
           f"Leave requests adjusted automatically: {cancelled} cancelled, {trimmed} shortened",
           f"Заявки на отпуск скорректированы автоматически: отменено {cancelled}, сокращено {trimmed}", "auto", "system", done=True)
    tb.add("documents", f"Concediu neefectuat calculat: {unused} zile de compensat",
           f"Unused leave calculated: {unused} days to compensate",
           f"Неиспользованный отпуск рассчитан: дней к компенсации {unused}", "auto", "system", done=True)
    if reassigned:
        tb.add("documents", f"{reassigned} sarcini deschise reatribuite către {to_name}",
               f"{reassigned} open tasks reassigned to {to_name}",
               f"Открытые задачи ({reassigned}) переданы: {to_name}", "auto", "system", done=True)
    tb.add("documents", "Drafturi generate: decizie de încetare, proces-verbal, adeverință",
           "Drafts generated: termination decision, handover protocol, certificate",
           "Черновики подготовлены: приказ об увольнении, акт приёма-передачи, справка", "auto", "system", done=True)
    tb.add("documents", "Plan de predare generat", "Handover plan generated", "План передачи дел подготовлен", "ai", "system", done=True)
    tb.add("documents", f"{len(questions)} întrebări pentru exit interview generate",
           f"{len(questions)} exit interview questions generated",
           f"Вопросы для выходного интервью подготовлены ({len(questions)})", "ai", "system", done=True)
    tb.add("documents", "Verifică și semnează decizia de încetare", "Review and sign the termination decision",
           "Проверить и подписать приказ о прекращении договора", "human", "hr", due=L - timedelta(days=3), link_type="document")
    tb.add("documents", "Înregistrează încetarea în REVISAL", "File the termination in REVISAL", "Внести прекращение договора в REVISAL",
           "human", "hr", due=L)
    tb.add("documents", f"Calculează lichidarea finală (inclusiv {unused} zile de concediu)",
           f"Calculate final pay (including {unused} leave days)",
           f"Рассчитать окончательный расчёт (включая {unused} дн. отпуска)", "human", "finance", due=L)

    for r in employee.responsibilities:
        tb.add("handover", f"Predă: {r} către {to_name}", f"Hand over: {r} to {to_name}", f"Передать: {r}, принимает {to_name}",
               "human", "employee", assignee_id=employee.id, due=L - timedelta(days=2))
    tb.add("handover", "Confirmă că predarea este completă", "Confirm the handover is complete", "Подтвердить, что передача дел завершена",
           "human", "manager", assignee_id=manager.id if manager else None, due=L - timedelta(days=1))

    for e in equipment:
        tb.add("equipment", f"Recuperează: {e.name}", f"Collect: {e.name}", f"Забрать: {e.name}", "human", "it", due=L,
               detail=e.serial, link_type="equipment", link_id=e.id)
    for a in access:
        tb.add("access", f"Dezactivează accesul: {a.system}", f"Revoke access: {a.system}", f"Отключить доступ: {a.system}",
               "human", "it", due=L, link_type="access", link_id=a.id)

    tb.add("final", "Desfășoară exit interview-ul", "Run the exit interview", "Провести выходное интервью", "human", "manager",
           assignee_id=manager.id if manager else None, due=L - timedelta(days=1))
    tb.add("final", "Emite adeverința și predă documentele salariatului", "Issue the certificate and hand over documents",
           "Выдать справку и передать документы сотруднику", "human", "hr", due=L)

    db.flush()
    if actor.role == "manager":
        process.approved_by_id, process.approved_at = actor.id, now()
        from .automation import on_departure_authorized
        on_departure_authorized(db, process)
    log_action(db, actor, "offboarding.created", "process", process.id, employee=employee.full_name,
               last_day=L.isoformat(), reason=data.reason, cancelled_leaves=cancelled, reassigned=reassigned, ai=ai_mode)
    recipients = set(approver_user_ids(db, employee)) | set(users_with_role(db, "admin"))
    if receiver and (uid := user_for_employee(db, receiver.id)):
        recipients.add(uid)
    notify(db, recipients,
           (f"Plecare înregistrată: {employee.full_name}", f"Departure registered: {employee.full_name}",
            f"Зарегистрирован уход: {employee.full_name}"),
           (f"Ultima zi: {gen.fmt_date(L, 'ro')}. Predare către {to_name}.", f"Last day: {gen.fmt_date(L, 'en')}. Handover to {to_name}.",
            f"Последний день: {gen.fmt_date(L, 'ru')}. Дела принимает {to_name}."),
           f"/offboarding/{process.id}", skip_user_id=actor.id)
    return process


def confirm_offboarding(db: Session, actor: CurrentUser, process: Process) -> None:
    if process.kind != "offboarding" or process.status not in ("in_progress", "awaiting_confirmation"):
        raise ProcessError("process.invalid_state")
    if any(t.status != "done" for t in process.tasks):
        raise ProcessError("offboarding.tasks_open")
    emp = process.employee
    process.status = "completed"
    process.completed_by_id = actor.id
    process.completed_at = now()
    emp.status = "archived"
    emp.archived_at = now()
    today = date.today()
    for a in db.scalars(select(SystemAccess).where(SystemAccess.employee_id == emp.id, SystemAccess.status != "revoked")):
        a.status, a.revoked_at = "revoked", today
    for e in db.scalars(select(Equipment).where(Equipment.employee_id == emp.id, Equipment.status != "returned")):
        e.status, e.returned_at = "returned", today
    user = db.scalar(select(User).where(User.employee_id == emp.id))
    if user:
        user.is_active = False
    # Direct reports move up one level so nobody is left without a manager.
    for report in db.scalars(select(Employee).where(Employee.manager_id == emp.id, Employee.status != "archived")):
        report.manager_id = emp.manager_id
    log_action(db, actor, "offboarding.completed", "process", process.id, employee=emp.full_name)
    notify(db, users_with_role(db, "admin"),
           (f"Offboarding finalizat: {emp.full_name}", f"Offboarding completed: {emp.full_name}", f"Офбординг завершён: {emp.full_name}"),
           ("Angajatul a fost mutat în arhivă.", "The employee was moved to the archive.", "Сотрудник перенесён в архив."),
           f"/offboarding/{process.id}", skip_user_id=actor.id)


# ================================================================ tasks


def can_complete_task(db: Session, actor: CurrentUser, task: Task) -> bool:
    from ..security import manages

    if task.executor != "human":
        return False
    if actor.role == "admin":
        return True
    if actor.role == "manager":
        return manages(db, actor, task.process.employee) or task.assignee_employee_id == actor.employee_id
    return task.assignee_employee_id is not None and task.assignee_employee_id == actor.employee_id


def set_task_status(db: Session, actor: CurrentUser, task: Task, done: bool) -> None:
    process = task.process
    if process.status in ("completed", "cancelled"):
        raise ProcessError("process.closed")
    if process.status == "pending_approval":
        raise ProcessError("process.not_approved")
    if not can_complete_task(db, actor, task):
        raise ProcessError("task.forbidden", 403)
    if (task.status == "done") == done:
        return
    task.status = "done" if done else "todo"
    task.completed_at = now() if done else None
    task.completed_by = actor.name if done else None
    _apply_task_effect(db, task, done)
    log_action(db, actor, "task.completed" if done else "task.reopened", "task", task.id,
               task=task.title_ro, employee=process.employee.full_name, process=process.kind)
    _update_process_state(db, actor, process)


def _apply_task_effect(db: Session, task: Task, done: bool) -> None:
    """Completing a linked task changes the real record it refers to."""
    today = date.today()
    if task.link_type == "equipment" and task.link_id:
        e = db.get(Equipment, task.link_id)
        if e:
            if task.process.kind == "onboarding":
                e.status, e.assigned_at = ("assigned", today) if done else ("pending", None)
            else:
                e.status, e.returned_at = ("returned", today) if done else ("assigned", None)
    elif task.link_type == "access" and task.link_id:
        a = db.get(SystemAccess, task.link_id)
        if a:
            if task.process.kind == "onboarding":
                a.status, a.granted_at = ("active", today) if done else ("pending", None)
            else:
                a.status, a.revoked_at = ("revoked", today) if done else ("active", None)


def _update_process_state(db: Session, actor: CurrentUser, process: Process) -> None:
    all_done = all(t.status == "done" for t in process.tasks)
    emp = process.employee
    if process.kind == "onboarding":
        if all_done and process.status == "in_progress":
            process.status = "completed"
            process.completed_at = now()
            process.completed_by_id = actor.id
            emp.status = "active"
            log_action(db, None, "onboarding.completed", "process", process.id, employee=emp.full_name)
            notify(db, set(approver_user_ids(db, emp)) | set(users_with_role(db, "admin")),
                   (f"Onboarding finalizat: {emp.full_name}", f"Onboarding completed: {emp.full_name}",
                    f"Онбординг завершён: {emp.full_name}"),
                   ("Toate sarcinile au fost bifate.", "All tasks are done.", "Все задачи выполнены."),
                   f"/onboarding/{process.id}", skip_user_id=actor.id)
    else:
        if all_done and process.status == "in_progress":
            process.status = "awaiting_confirmation"
            notify(db, approver_user_ids(db, emp),
                   (f"Confirmă finalizarea offboarding: {emp.full_name}", f"Confirm offboarding completion: {emp.full_name}",
                    f"Подтвердите завершение офбординга: {emp.full_name}"),
                   ("Toate sarcinile sunt bifate.", "All tasks are done.", "Все задачи выполнены."),
                   f"/offboarding/{process.id}", skip_user_id=actor.id)
        elif not all_done and process.status == "awaiting_confirmation":
            process.status = "in_progress"


def process_progress(process: Process) -> dict:
    total = len(process.tasks)
    done = sum(1 for t in process.tasks if t.status == "done")
    by_exec = {k: sum(1 for t in process.tasks if t.executor == k) for k in ("auto", "ai", "human")}
    overdue = sum(1 for t in process.tasks if t.status == "todo" and t.due_date and t.due_date < date.today())
    return {"total": total, "done": done, "percent": round(done * 100 / total) if total else 0,
            "by_executor": by_exec, "overdue": overdue}
