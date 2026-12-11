"""Demo data for Nordvia Tech SRL (fictional company). Dates are relative to today.

Run directly to rebuild the database:  python -m app.seed
Onboarding and offboarding cases are created through the real service functions
(with AI forced to demo mode), so seeded data has the same shape as live data.
"""

import asyncio
import json
from datetime import date, datetime, time, timedelta
from types import SimpleNamespace

from sqlalchemy import select

from .activity import notify
from .ai import generators as gen
from .config import settings, seeding_context
from .database import Base, SessionLocal, engine
from .models import (AuditLog, Department, Document, Employee, Equipment, LeaveRequest, Notification, Policy, Process,
                     SystemAccess, Task, User)
from .security import CurrentUser, hash_password
from .services import catalog, documents
from .services import processes as svc
from .services.leave import analyze_leave
from .services.workdays import count_working_days, next_working_day

DEMO_PASSWORD = "demo1234"


def make_cnp(birth: date, female: bool, county: int, seq: int) -> str:
    s = (2 if female else 1) if birth.year < 2000 else (6 if female else 5)
    base = f"{s}{birth.year % 100:02d}{birth.month:02d}{birth.day:02d}{county:02d}{seq:03d}"
    check = sum(int(base[i]) * int("279146358279"[i]) for i in range(12)) % 11
    return base + str(1 if check == 10 else check)


DEPARTMENTS = [
    ("MGMT", "Conducere", "Leadership", 0.5),
    ("ENG", "Dezvoltare software", "Software Engineering", 0.6),
    ("SALES", "Vânzări", "Sales", 0.5),
    ("MKT", "Marketing", "Marketing", 0.5),
    ("FIN", "Financiar", "Finance", 0.5),
    ("SUP", "Suport clienți", "Customer Support", 0.6),
    ("ADM", "Resurse umane și IT", "HR & IT", 0.5),
]
DEPARTMENTS_RU = {"MGMT": "Руководство", "ENG": "Разработка ПО", "SALES": "Продажи", "MKT": "Маркетинг",
                  "FIN": "Финансы", "SUP": "Поддержка клиентов", "ADM": "HR и IT"}

# key, first, last, position, dept, manager key, hire date, female, birth, work mode, carried, responsibilities
PEOPLE = [
    ("alexandra", "Alexandra", "Stan", "Director General", "MGMT", None, date(2017, 3, 1), True, date(1981, 5, 14), "office", 3,
     ["Strategia și bugetul anual", "Relația cu investitorii", "Aprobarea angajărilor"]),
    ("vlad", "Vlad", "Georgescu", "Head of Engineering", "ENG", "alexandra", date(2018, 6, 11), False, date(1986, 9, 2), "hybrid", 2,
     ["Planificarea sprinturilor", "Arhitectura platformei", "Recrutare tehnică"]),
    ("mihai", "Mihai", "Popa", "Backend Developer", "ENG", "vlad", date(2022, 2, 14), False, date(1994, 11, 23), "hybrid", 2,
     ["API-ul de facturare", "Integrarea cu procesatorul de plăți", "Joburile de raportare nocturne"]),
    ("ana", "Ana", "Dumitrescu", "Frontend Developer", "ENG", "vlad", date(2021, 9, 1), True, date(1996, 2, 8), "hybrid", 0,
     ["Aplicația web pentru clienți", "Design system-ul intern"]),
    ("bogdan", "Bogdan", "Ilie", "QA Engineer", "ENG", "vlad", date(2023, 4, 3), False, date(1997, 7, 30), "office", 0,
     ["Testele automate end-to-end", "Planul de testare pentru release-uri"]),
    ("irina", "Irina", "Matei", "DevOps Engineer", "ENG", "vlad", date(2020, 1, 20), True, date(1990, 12, 5), "remote", 4,
     ["Infrastructura cloud", "Pipeline-urile CI/CD", "Monitorizare și alerte"]),
    ("sorin", "Sorin", "Neagu", "Mobile Developer", "ENG", "vlad", date(2019, 10, 7), False, date(1991, 4, 17), "hybrid", 1,
     ["Aplicația mobilă iOS", "Aplicația mobilă Android", "Publicarea în App Store și Google Play"]),
    ("larisa", "Larisa", "Constantin", "Head of Sales", "SALES", "alexandra", date(2019, 2, 4), True, date(1988, 1, 26), "hybrid", 0,
     ["Ținte comerciale trimestriale", "Conturile strategice", "Echipa de vânzări"]),
    ("daniel", "Daniel", "Radu", "Account Executive", "SALES", "larisa", date(2022, 7, 18), False, date(1993, 6, 11), "hybrid", 0,
     ["Portofoliul de clienți din retail", "Ofertele pentru clienți noi"]),
    ("andreea", "Andreea", "Vasile", "Marketing Manager", "MKT", "alexandra", date(2020, 5, 11), True, date(1989, 3, 3), "hybrid", 0,
     ["Campaniile de generare de lead-uri", "Bugetul de marketing"]),
    ("cosmin", "Cosmin", "Barbu", "Content & SEO Specialist", "MKT", "andreea", date(2023, 1, 9), False, date(1998, 10, 19), "remote", 0,
     ["Blogul companiei", "Optimizarea SEO a site-ului"]),
    ("gabriela", "Gabriela", "Moldovan", "Contabil-șef", "FIN", "alexandra", date(2018, 1, 15), True, date(1979, 8, 21), "office", 5,
     ["Închiderea de lună", "Declarațiile fiscale", "Relația cu auditorul"]),
    ("paul", "Paul", "Enache", "Analist financiar", "FIN", "gabriela", date(2024, 3, 4), False, date(1999, 1, 12), "hybrid", 0,
     ["Raportarea lunară de cash-flow", "Bugetarea pe departamente"]),
    ("elena", "Elena", "Toma", "Customer Support Lead", "SUP", "alexandra", date(2019, 8, 19), True, date(1990, 5, 29), "office", 0,
     ["Turele echipei de suport", "Escaladările către dezvoltare"]),
    ("robert", "Robert", "Sandu", "Customer Support Specialist", "SUP", "elena", date(2021, 11, 1), False, date(1995, 9, 14), "hybrid", 0,
     ["Tichetele de nivel 1", "Baza de cunoștințe"]),
    ("cristina", "Cristina", "Dobre", "Specialist Resurse Umane", "ADM", "alexandra", date(2019, 4, 1), True, date(1992, 2, 18), "office", 0,
     ["Recrutare și onboarding", "Evidența concediilor", "Dosarele de personal și REVISAL"]),
    ("radu", "Radu", "Ionescu", "Administrator IT & Sisteme", "ADM", "alexandra", date(2018, 9, 3), False, date(1987, 12, 1), "office", 1,
     ["Conturile și accesul la sisteme", "Inventarul de echipamente", "Securitatea IT"]),
    ("marius", "Marius", "Pavel", "Account Executive", "SALES", "larisa", date(2021, 3, 15), False, date(1992, 7, 7), "hybrid", 0,
     ["Portofoliul de clienți din logistică"]),
]

STREETS = ["Str. Observatorului 12", "Str. Dorobanților 44", "Calea Florești 87", "Str. Horea 9", "Bd. 21 Decembrie 1989 101",
           "Str. Fabricii 3", "Str. Moților 58", "Str. Teodor Mihali 20", "Calea Turzii 140", "Str. Donath 31"]

# Russian versions of the policies: (title, content, search keywords)
POLICIES_RU = {
    "leave": ("Политика ежегодных отпусков",
              "Каждый сотрудник имеет право минимум на 21 рабочий день ежегодного отпуска (в первый год пропорционально отработанному времени). "
              "Заявки подаются в Relevo не позднее чем за 5 рабочих дней. Государственные праздники из остатка не вычитаются. "
              "Неиспользованные дни переносятся на следующий год и должны быть использованы в течение 18 месяцев. Руководитель может отказать "
              "или перенести отпуск, если присутствие в команде опускается ниже минимума отдела (60% в Разработке ПО и Поддержке клиентов, 50% в остальных).",
              "отпуск остаток дни перенос заявка"),
    "sick": ("Больничный",
             "Больничный регистрируется в Relevo в первый день отсутствия, больничный лист передаётся в HR в течение 3 рабочих дней. "
             "Первые 5 календарных дней оплачивает работодатель, остальные оплачиваются из фонда медицинского страхования (FNUASS). "
             "Больничный не уменьшает остаток ежегодного отпуска.",
             "больничный болезнь больничный лист"),
    "family": ("Дни по семейным обстоятельствам",
               "Оплачиваемые выходные, которые не уменьшают ежегодный отпуск: собственная свадьба 5 дней, рождение ребёнка 5 дней "
               "(плюс отпуск отца), свадьба ребёнка 2 дня, смерть супруга, ребёнка, родителя или родителя супруга 3 дня.",
               "семейные обстоятельства свадьба рождение смерть"),
    "remote": ("Политика удалённой работы",
               "Стандартный формат гибридный: минимум 2 дня в неделю в офисе в Клуж-Напоке (для технических команд вторник и четверг). "
               "Роли с пометкой remote работают полностью удалённо, раз в квартал команда собирается в офисе. Рабочее оборудование "
               "предоставляет компания; к данным компании подключаются только через VPN.",
               "удаленка удаленная работа гибрид офис"),
    "probation": ("Испытательный срок и онбординг",
                  "Испытательный срок составляет 90 календарных дней для исполнительских должностей и 120 дней для руководящих. "
                  "Каждый новый сотрудник получает наставника, план адаптации на 90 дней и встречи по итогам 30, 60 и 90 дней. "
                  "Договор вносится в REVISAL не позднее чем за день до начала работы.",
                  "испытательный срок онбординг адаптация наставник найм"),
    "notice": ("Предупреждение об увольнении и прекращение договора",
               "При увольнении по собственному желанию срок предупреждения составляет 20 рабочих дней для исполнительских должностей "
               "и 45 рабочих дней для руководящих. В последний день сдаётся оборудование, отключается доступ к системам и выдаётся справка о стаже. "
               "Неиспользованные дни отпуска компенсируются деньгами при окончательном расчёте.",
               "увольнение предупреждение уход офбординг"),
    "equipment": ("Рабочее оборудование",
                  "Ноутбук, монитор, рабочий телефон и пропуск принадлежат компании и закрепляются в Relevo за сотрудником. "
                  "О потере или поломке сообщают в IT в тот же день. При уходе оборудование возвращается по акту приёма-передачи.",
                  "оборудование ноутбук телефон пропуск возврат"),
    "gdpr": ("Защита персональных данных",
             "Персональные данные сотрудников (CNP, адрес, телефон, медицинские данные) видны только самому сотруднику и администратору HR. "
             "Руководители видят замаскированные значения. Каждый просмотр незамаскированных данных записывается в журнал аудита. "
             "Тип больничного или отпуска по уходу за ребёнком видят только непосредственные руководители; коллеги видят просто «отсутствует».",
             "персональные данные конфиденциальность gdpr"),
}

POLICIES = [
    ("leave", "Politica de concedii de odihnă", "Annual leave policy",
     "Fiecare angajat are dreptul la cel puțin 21 de zile lucrătoare de concediu de odihnă pe an (pro rata în primul an). "
     "Cererile se depun în Relevo cu cel puțin 5 zile lucrătoare înainte. Zilele de sărbătoare legală nu se scad din sold. "
     "Zilele neefectuate se reportează în anul următor și trebuie efectuate în cel mult 18 luni. Managerul poate refuza sau "
     "amâna o cerere dacă prezența în echipă scade sub pragul minim al departamentului (60% în Dezvoltare software și Suport clienți, 50% în rest).",
     "Every employee is entitled to at least 21 working days of annual leave per year (pro rata in the first year). "
     "Requests are filed in Relevo at least 5 working days in advance. Public holidays are not deducted. Unused days carry "
     "over to the next year and must be taken within 18 months. A manager may refuse or postpone a request if team presence "
     "drops below the department minimum (60% in Software Engineering and Customer Support, 50% elsewhere).",
     "concediu odihna sold zile leave annual balance vacation reportare carry"),
    ("sick", "Concediul medical", "Sick leave",
     "Concediul medical se înregistrează în Relevo în prima zi de absență, iar certificatul medical se trimite către HR în cel mult 3 zile lucrătoare. "
     "Primele 5 zile calendaristice sunt plătite de angajator, restul din bugetul FNUASS. Concediul medical nu afectează soldul de concediu de odihnă.",
     "Sick leave is recorded in Relevo on the first day of absence and the medical certificate is sent to HR within 3 working days. "
     "The first 5 calendar days are paid by the employer, the rest by the national health insurance fund. Sick leave does not reduce the annual leave balance.",
     "medical boala certificat sick illness certificate"),
    ("family", "Zile libere pentru evenimente familiale", "Family event leave",
     "Se acordă zile libere plătite, fără a afecta concediul de odihnă: căsătoria salariatului 5 zile, nașterea unui copil 5 zile "
     "(plus concediul paternal), căsătoria unui copil 2 zile, decesul soțului/soției, al unui copil, părinte sau socru 3 zile.",
     "Paid days off that do not affect annual leave: own wedding 5 days, birth of a child 5 days (plus paternity leave), "
     "a child's wedding 2 days, death of a spouse, child, parent or parent-in-law 3 days.",
     "eveniment familial casatorie nastere deces family wedding birth death"),
    ("remote", "Politica de telemuncă", "Remote work policy",
     "Modelul standard este hibrid: minimum 2 zile pe săptămână la biroul din Cluj-Napoca (marți și joi pentru echipele tehnice). "
     "Rolurile marcate „remote” lucrează integral de la distanță, cu o întâlnire de echipă la birou o dată pe trimestru. "
     "Echipamentul de lucru este asigurat de companie; datele companiei se accesează doar prin VPN.",
     "The standard model is hybrid: at least 2 days a week at the Cluj-Napoca office (Tuesday and Thursday for technical teams). "
     "Roles marked remote work fully remotely, with an in-office team day once per quarter. Work equipment is provided by the "
     "company; company data is accessed only through the VPN.",
     "telemunca remote hibrid birou work from home hybrid office vpn"),
    ("probation", "Perioada de probă și onboarding", "Probation and onboarding",
     "Perioada de probă este de 90 de zile calendaristice pentru funcțiile de execuție și 120 de zile pentru funcțiile de conducere. "
     "Fiecare angajat nou primește un buddy, un plan de adaptare pe 90 de zile și discuții de evaluare la 30, 60 și 90 de zile. "
     "Contractul se înregistrează în REVISAL cel târziu cu o zi înainte de începerea activității.",
     "Probation is 90 calendar days for individual contributor roles and 120 days for management roles. Every new employee gets "
     "a buddy, a 90 day adaptation plan and review talks at 30, 60 and 90 days. The contract is filed in REVISAL at least one day "
     "before the start date.",
     "proba onboarding adaptare angajare buddy probation new hire revisal"),
    ("notice", "Preavizul și încetarea contractului", "Notice period and termination",
     "La demisie, preavizul este de 20 de zile lucrătoare pentru funcțiile de execuție și 45 de zile lucrătoare pentru funcțiile de conducere. "
     "În ultima zi se predau echipamentele, se dezactivează accesul la sisteme și se eliberează adeverința de vechime. "
     "Zilele de concediu neefectuate se compensează în bani la lichidare.",
     "On resignation, notice is 20 working days for individual contributor roles and 45 working days for management roles. "
     "On the last day equipment is returned, system access is removed and the employment certificate is issued. "
     "Unused leave days are paid out with the final salary.",
     "preaviz demisie incetare plecare offboarding notice resignation termination leaving"),
    ("equipment", "Echipamente de lucru", "Work equipment",
     "Laptopul, monitorul, telefonul de serviciu și cardul de acces sunt proprietatea companiei și se înregistrează în Relevo pe numele angajatului. "
     "Pierderea sau defectarea se anunță la IT în aceeași zi. La plecare, echipamentele se returnează pe bază de proces-verbal.",
     "Laptop, monitor, work phone and access card are company property and are recorded in Relevo against the employee. "
     "Loss or damage is reported to IT the same day. When leaving, equipment is returned with a signed handover protocol.",
     "echipament laptop telefon card returnare equipment phone return"),
    ("gdpr", "Protecția datelor personale", "Personal data protection",
     "Datele personale ale angajaților (CNP, adresă, telefon, date medicale) sunt vizibile doar persoanei în cauză și administratorului HR. "
     "Managerii văd datele mascate. Fiecare acces la date nemascate se înregistrează în jurnalul de audit. Tipul concediului medical sau parental "
     "este vizibil doar managerilor direcți; colegii văd doar „absent”.",
     "Employees' personal data (personal ID, address, phone, medical data) is visible only to the person and the HR administrator. "
     "Managers see masked values. Every access to unmasked data is written to the audit log. The type of sick or parental leave is "
     "visible only to direct managers; colleagues just see absent.",
     "gdpr date personale confidentialitate privacy personal data cnp"),
]


def _dt(d: date, hour: int = 10, minute: int = 0) -> datetime:
    return datetime.combine(d, time(hour, minute))


def _done_by(t: Task, emp: dict) -> str:
    """Name of the person who would have ticked a seeded task."""
    if t.assignee_employee_id:
        return t.assignee.full_name
    if t.assignee_type == "manager":
        return t.process.employee.manager.full_name
    return emp["radu"].full_name  # HR, IT and finance steps are handled by the admin while HR is on leave


def _backdate_system_steps(p: Process) -> None:
    """Steps the system ran at creation carry the creation time, not the seeding time."""
    for t in p.tasks:
        if t.executor != "human" and t.status == "done":
            t.completed_at = p.created_at


def reset_and_seed(target_engine=None, session_factory=None) -> None:
    target_engine = target_engine if target_engine is not None else engine
    session_factory = session_factory if session_factory is not None else SessionLocal
    Base.metadata.drop_all(target_engine)
    Base.metadata.create_all(target_engine)
    flag = seeding_context.set(True)
    try:
        asyncio.run(_seed(session_factory)) if not _loop_running() else _run_in_thread(session_factory)
    finally:
        seeding_context.reset(flag)


def _loop_running() -> bool:
    try:
        asyncio.get_running_loop()
        return True
    except RuntimeError:
        return False


def _run_in_thread(session_factory) -> None:
    import threading
    from contextvars import copy_context

    error: list[BaseException] = []

    def target():
        try:
            asyncio.run(_seed(session_factory))
        except BaseException as exc:  # pragma: no cover
            error.append(exc)

    context = copy_context()
    t = threading.Thread(target=lambda: context.run(target))
    t.start()
    t.join()
    if error:
        raise error[0]


async def _seed(session_factory=SessionLocal) -> None:
    T = date.today()
    Y = T.year
    db = session_factory()
    try:
        depts = {}
        for code, ro, en, cov in DEPARTMENTS:
            d = Department(code=code, name_ro=ro, name_en=en, name_ru=DEPARTMENTS_RU[code], min_coverage=cov)
            db.add(d)
            depts[code] = d
        db.flush()

        emp: dict[str, Employee] = {}
        for i, (key, first, last, pos, dcode, mkey, hired, female, birth, mode, carried, resp) in enumerate(PEOPLE):
            e = Employee(
                first_name=first, last_name=last, email=f"{catalog.slug(first)}.{catalog.slug(last)}@nordvia.demo",
                personal_email=f"{catalog.slug(first)}.{catalog.slug(last)}@example.com",
                phone=f"+40 7{(i * 37 + 21) % 90 + 10:02d} {(i * 113 + 400) % 900 + 100:03d} {(i * 71 + 250) % 900 + 100:03d}",
                personal_id=make_cnp(birth, female, 12, 100 + i * 7), address=f"{STREETS[i % len(STREETS)]}, Cluj-Napoca",
                birth_date=birth, position=pos, track=catalog.DEPARTMENT_TRACK[dcode], department_id=depts[dcode].id,
                manager_id=emp[mkey].id if mkey else None, hire_date=hired, status="active", work_mode=mode,
                annual_leave_days=21 if pos not in ("Director General",) else 25, carried_over_days=carried,
                responsibilities_json=json.dumps(resp, ensure_ascii=False), avatar_hue=(i * 47 + 190) % 360,
            )
            db.add(e)
            db.flush()
            emp[key] = e

        heads = {"MGMT": "alexandra", "ENG": "vlad", "SALES": "larisa", "MKT": "andreea", "FIN": "gabriela", "SUP": "elena", "ADM": "radu"}
        for code, key in heads.items():
            depts[code].head_id = emp[key].id

        # Equipment and access for current staff
        for key, e in emp.items():
            for kind, name in catalog.equipment_for(e.track, e.work_mode):
                db.add(Equipment(employee_id=e.id, kind=kind, name=name, serial=f"NV-{kind[:2].upper()}-{1000 + e.id * 13 + len(kind)}",
                                 status="assigned", assigned_at=e.hire_date))
            for s in catalog.systems_for(e.track):
                db.add(SystemAccess(employee_id=e.id, system=s, status="active", granted_at=e.hire_date))

        # Accounts: three demo logins plus a personal account for everyone else
        demo_emails = {"alexandra": ("manager@nordvia.demo", "manager"), "radu": ("admin@nordvia.demo", "admin"),
                       "mihai": ("angajat@nordvia.demo", "employee"), "vlad": ("vlad.georgescu@nordvia.demo", "manager")}
        pw = hash_password(DEMO_PASSWORD)
        users: dict[str, User] = {}
        for key, e in emp.items():
            email, role = demo_emails.get(key, (e.email, "employee"))
            u = User(email=email, password_hash=pw, role=role, employee_id=e.id, is_active=key != "marius")
            db.add(u)
            users[key] = u
        for code, tro, ten, cro, cen, kw in POLICIES:
            tru, cru, kw_ru = POLICIES_RU[code]
            db.add(Policy(code=code, title_ro=tro, title_en=ten, title_ru=tru, content_ro=cro, content_en=cen, content_ru=cru,
                          keywords=f"{kw} {kw_ru}"))
        db.flush()

        admin = CurrentUser(users["radu"], emp["radu"])
        ceo = CurrentUser(users["alexandra"], emp["alexandra"])

        # ------------------------------------------------------------------ leave history
        def leave(key, typ, start, end, status, created_ago, decided_ago=None, comment=None, decision=None, decider="alexandra"):
            r = LeaveRequest(employee_id=emp[key].id, leave_type=typ, start_date=start, end_date=end,
                             working_days=count_working_days(start, end), status=status, comment=comment,
                             created_at=_dt(T - timedelta(days=created_ago), 9, 15),
                             decided_by_id=users[decider].id if decided_ago is not None else None,
                             decided_at=_dt(T - timedelta(days=decided_ago), 16, 40) if decided_ago is not None else None,
                             decision_comment=decision)
            db.add(r)
            db.flush()
            return r

        past = [
            ("mihai", "annual", date(Y, 4, 14), date(Y, 4, 17), "approved", "vlad"),
            ("mihai", "annual", date(Y, 7, 13), date(Y, 7, 24), "approved", "vlad"),
            ("ana", "annual", date(Y, 8, 3), date(Y, 8, 14), "approved", "vlad"),
            ("irina", "annual", date(Y, 6, 22), date(Y, 7, 3), "approved", "vlad"),
            ("vlad", "annual", date(Y, 7, 6), date(Y, 7, 17), "approved", "alexandra"),
            ("bogdan", "annual", date(Y, 9, 14), date(Y, 9, 18), "approved", "vlad"),
            ("sorin", "annual", date(Y, 5, 18), date(Y, 5, 22), "approved", "vlad"),
            ("larisa", "annual", date(Y, 5, 4), date(Y, 5, 8), "approved", "alexandra"),
            ("daniel", "annual", date(Y, 6, 8), date(Y, 6, 12), "approved", "alexandra"),
            ("andreea", "family", date(Y, 10, 8), date(Y, 10, 9), "approved", "alexandra"),
            ("andreea", "annual", date(Y, 8, 17), date(Y, 8, 28), "approved", "alexandra"),
            ("cosmin", "annual", date(Y, 11, 2), date(Y, 11, 6), "approved", "alexandra"),
            ("gabriela", "annual", date(Y, 8, 3), date(Y, 8, 14), "approved", "alexandra"),
            ("elena", "annual", date(Y, 7, 20), date(Y, 7, 31), "approved", "alexandra"),
            ("robert", "sick", date(Y, 3, 2), date(Y, 3, 4), "approved", "alexandra"),
            ("robert", "annual", date(Y, 8, 24), date(Y, 9, 4), "approved", "alexandra"),
            ("alexandra", "annual", date(Y, 8, 10), date(Y, 8, 21), "approved", "alexandra"),
            ("radu", "annual", date(Y, 9, 7), date(Y, 9, 11), "approved", "alexandra"),
            ("cristina", "annual", date(Y, 6, 15), date(Y, 6, 19), "approved", "alexandra"),
        ]
        for key, typ, s, e_, st, decider in past:
            if e_ < T:
                ago = max(1, (T - s).days + 14)
                leave(key, typ, s, e_, st, ago, ago - 1, decider=decider)

        leave("mihai", "annual", date(Y, 10, 19), date(Y, 10, 23), "rejected", (T - date(Y, 10, 19)).days + 10,
              (T - date(Y, 10, 19)).days + 9, comment="Vacanță scurtă",
              decision="În săptămâna aceea lansăm versiunea 3.2. Te rog alege altă săptămână.", decider="vlad")
        leave("paul", "annual", T - timedelta(days=33), T - timedelta(days=31), "rejected", 45, 44,
              decision="Sunt zilele de închidere de lună. Propune te rog săptămâna următoare.", decider="alexandra")
        paul_s = next_working_day(T - timedelta(days=21))
        leave("paul", "annual", paul_s, paul_s + timedelta(days=1), "approved", 30, 29)

        # Current and upcoming
        leave("bogdan", "sick", T - timedelta(days=2), T + timedelta(days=2), "approved", 2, 2, decider="vlad")
        leave("cristina", "parental", T - timedelta(days=4), T + timedelta(days=360), "approved", 40, 39,
              comment="Concediu de creștere a copilului")
        leave("ana", "annual", T + timedelta(days=10), T + timedelta(days=20), "approved", 20, 19, comment="Sărbătorile cu familia", decider="vlad")
        leave("vlad", "annual", T + timedelta(days=17), T + timedelta(days=21), "approved", 25, 24)
        leave("larisa", "annual", T + timedelta(days=18), T + timedelta(days=20), "approved", 22, 21)
        leave("sorin", "annual", T + timedelta(days=33), T + timedelta(days=37), "approved", 30, 29, decider="vlad")

        pend_irina = leave("irina", "annual", T + timedelta(days=11), T + timedelta(days=22), "pending", 3,
                           comment="Plec la părinți de sărbători, pot fi de gardă online pentru incidente critice.")
        pend_robert = leave("robert", "annual", T + timedelta(days=12), T + timedelta(days=13), "pending", 4,
                            comment="Două zile înainte de Crăciun.")
        pend_daniel = leave("daniel", "annual", T + timedelta(days=25), T + timedelta(days=29), "pending", 1,
                            comment="Vacanță la munte.")
        db.flush()

        # ------------------------------------------------------------------ onboarding (via the real service)
        teo_start = next_working_day(T - timedelta(days=18))
        teo = await svc.create_onboarding(db, ceo, SimpleNamespace(
            first_name="Teodora", last_name="Lungu", personal_email="teodora.lungu@example.com", phone="+40 745 220 318",
            personal_id=make_cnp(date(2000, 3, 9), True, 12, 411), position="Sales Development Representative",
            department_id=depts["SALES"].id, manager_id=emp["larisa"].id, buddy_id=emp["daniel"].id, start_date=teo_start,
            work_mode="hybrid", contract_type="permanent", annual_leave_days=21,
            notes="Vine din retail, are experiență cu clienții, dar nu a lucrat cu un CRM."), "ro")
        teo.created_at = _dt(teo_start - timedelta(days=7), 11, 5)
        teo.status, teo.approved_by_id, teo.approved_at = "in_progress", users["alexandra"].id, _dt(teo_start - timedelta(days=6), 9, 30)
        teo.employee.status = "onboarding"
        db.scalar(select(User).where(User.employee_id == teo.employee_id)).is_active = True
        for t in teo.tasks:
            if t.phase in ("before_start", "day_one") or (t.phase == "first_week" and t.assignee_type == "buddy"):
                if t.status == "todo":
                    t.status, t.completed_at, t.completed_by = "done", _dt(min(T, t.due_date or T), 15, 0), _done_by(t, emp)
                    svc._apply_task_effect(db, t, True)
        _backdate_system_steps(teo)
        for d in teo.documents:
            if d.kind == "required":
                d.status = "received"
            if d.code == "welcome_email":
                d.status = "approved"

        diana_start = next_working_day(T + timedelta(days=25))
        diana = await svc.create_onboarding(db, admin, SimpleNamespace(
            first_name="Diana", last_name="Florea", personal_email="diana.florea@example.com", phone="+40 752 610 447",
            personal_id=make_cnp(date(1998, 11, 2), True, 12, 512), position="Customer Support Specialist",
            department_id=depts["SUP"].id, manager_id=emp["elena"].id, buddy_id=emp["robert"].id, start_date=diana_start,
            work_mode="office", contract_type="permanent", annual_leave_days=21, notes=None), "ro")
        diana.created_at = _dt(T - timedelta(days=1), 14, 20)
        _backdate_system_steps(diana)
        for d in diana.documents:
            if d.code in ("id_copy", "diploma"):
                d.status = "received"

        # ------------------------------------------------------------------ offboarding (via the real service)
        sorin_last = next_working_day(T + timedelta(days=12))
        sorin = await svc.create_offboarding(db, ceo, SimpleNamespace(
            employee_id=emp["sorin"].id, last_day=sorin_last, reason="resignation", handover_to_id=emp["mihai"].id,
            notes="Pleacă la o companie din Berlin. Relație bună, ar reveni în viitor."), "ro")
        sorin.created_at = _dt(T - timedelta(days=8), 10, 10)
        done_titles = ("Verifică și semnează decizia",)
        for t in sorin.tasks:
            if t.title_ro.startswith(done_titles) or t.title_ro.startswith("Predă: Aplicația mobilă iOS"):
                t.status, t.completed_at, t.completed_by = "done", _dt(T - timedelta(days=3), 12, 0), _done_by(t, emp)
        _backdate_system_steps(sorin)

        # Completed offboarding (archived employee), built directly with past dates
        m = emp["marius"]
        m_last = T - timedelta(days=40)
        while m_last.weekday() >= 5:
            m_last -= timedelta(days=1)
        m.status, m.end_date, m.archived_at = "archived", m_last, _dt(m_last, 17, 0)
        for x in db.scalars(select(Equipment).where(Equipment.employee_id == m.id)):
            x.status, x.returned_at = "returned", m_last
        for x in db.scalars(select(SystemAccess).where(SystemAccess.employee_id == m.id)):
            x.status, x.revoked_at = "revoked", m_last
        m_facts = svc.offboarding_facts(m, "Larisa Constantin", "Daniel Radu", m_last, 20, "mutual", 5, None)
        m_ro = svc.localize_facts(m_facts, "ro")
        mp = Process(kind="offboarding", employee_id=m.id, status="completed", key_date=m_last, reason="mutual",
                     handover_to_id=emp["daniel"].id, created_by_id=users["alexandra"].id, created_at=_dt(m_last - timedelta(days=28)),
                     completed_by_id=users["alexandra"].id, completed_at=_dt(m_last, 17, 0), unused_leave_days=4, ai_mode="demo",
                     ai_plan=gen.handover_plan_template(m_ro, "ro"),
                     exit_questions_json=json.dumps(gen.exit_questions_template(m_ro, "ro"), ensure_ascii=False),
                     ai_facts_json=json.dumps(m_facts, ensure_ascii=False))
        db.add(mp)
        for i, (ph, ro, en, ru, ex) in enumerate([
            ("documents", f"Plecare înregistrată; ultima zi de lucru: {gen.fmt_date(m_last, 'ro')}", f"Departure registered; last working day: {gen.fmt_date(m_last, 'en')}",
             f"Увольнение зарегистрировано; последний рабочий день: {gen.fmt_date(m_last, 'ru')}", "auto"),
            ("documents", "Concediu neefectuat calculat: 4 zile de compensat", "Unused leave calculated: 4 days to compensate",
             "Неиспользованный отпуск рассчитан: дней к компенсации 4", "auto"),
            ("documents", "Drafturi generate: decizie de încetare, proces-verbal, adeverință", "Drafts generated: termination decision, handover protocol, certificate",
             "Черновики подготовлены: приказ об увольнении, акт приёма-передачи, справка", "auto"),
            ("documents", "Plan de predare generat", "Handover plan generated", "План передачи дел подготовлен", "ai"),
            ("documents", "Verifică și semnează decizia de încetare", "Review and sign the termination decision",
             "Проверить и подписать приказ о прекращении договора", "human"),
            ("documents", "Înregistrează încetarea în REVISAL", "File the termination in REVISAL", "Внести прекращение договора в REVISAL", "human"),
            ("handover", "Predă: Portofoliul de clienți din logistică către Daniel Radu", "Hand over: logistics client portfolio to Daniel Radu",
             "Передать: портфель клиентов из логистики, принимает Daniel Radu", "human"),
            ("equipment", "Recuperează: Lenovo ThinkPad T14", "Collect: Lenovo ThinkPad T14", "Забрать: Lenovo ThinkPad T14", "human"),
            ("access", "Dezactivează accesul: Google Workspace, Slack, HubSpot CRM", "Revoke access: Google Workspace, Slack, HubSpot CRM",
             "Отключить доступ: Google Workspace, Slack, HubSpot CRM", "human"),
            ("final", "Desfășoară exit interview-ul", "Run the exit interview", "Провести выходное интервью", "human"),
        ]):
            mp.tasks.append(Task(phase=ph, title_ro=ro, title_en=en, title_ru=ru, executor=ex, assignee_type="system" if ex != "human" else "hr",
                                 status="done", completed_at=_dt(m_last - timedelta(days=max(0, 10 - i))), completed_by="Radu Ionescu" if ex == "human" else "Relevo",
                                 sort_order=i, due_date=m_last))
        mp.documents.append(Document(kind="draft", code="termination", title_ro="Decizie de încetare a CIM", title_en="Employment termination decision",
                                     title_ru="Приказ о прекращении трудового договора", status="approved", generated_by="template", content=documents.termination_decision(m, m_last, "mutual", 87)))
        db.flush()

        # ------------------------------------------------------------------ AI explanations for pending requests (demo text)
        for r in (pend_irina, pend_robert, pend_daniel):
            a = analyze_leave(db, r.employee, r.leave_type, r.start_date, r.end_date, exclude_request_id=r.id)
            r.analysis_json = json.dumps(a, ensure_ascii=False)
            res = await gen.leave_explanation(a, r.comment, "ro")
            r.ai_explanation, r.ai_mode = res.text, res.mode
            from .activity import approver_user_ids
            notify(db, approver_user_ids(db, r.employee),
                   (f"Cerere de concediu: {r.employee.full_name}", f"Leave request: {r.employee.full_name}",
                    f"Заявка на отпуск: {r.employee.full_name}"),
                   (f"{r.working_days} zile lucrătoare", f"{r.working_days} working days", f"Рабочих дней: {r.working_days}"),
                   "/leave?tab=approvals")

        # ------------------------------------------------------------------ audit trail with realistic timestamps
        for a in db.scalars(select(AuditLog)):
            if a.action == "onboarding.created" and a.entity_id == teo.id:
                a.created_at = teo.created_at
            elif a.action == "onboarding.created" and a.entity_id == diana.id:
                a.created_at = diana.created_at
            elif a.action == "offboarding.created":
                a.created_at = sorin.created_at

        def audit(when: datetime, who: str, role: str, action: str, etype=None, eid=None, **details):
            u = users.get(who)
            db.add(AuditLog(created_at=when, user_id=u.id if u else None, actor_name=emp[who].full_name if who in emp else "Relevo",
                            actor_role=role, action=action, entity_type=etype, entity_id=eid,
                            details_json=json.dumps(details, ensure_ascii=False)))

        audit(teo.approved_at, "alexandra", "manager", "onboarding.approved", "process", teo.id, employee="Teodora Lungu")
        audit(_dt(T - timedelta(days=4), 9, 15), "robert", "employee", "leave.requested", "leave", pend_robert.id,
              employee="Robert Sandu", days=pend_robert.working_days)
        audit(_dt(T - timedelta(days=3), 9, 15), "irina", "employee", "leave.requested", "leave", pend_irina.id,
              employee="Irina Matei", days=pend_irina.working_days)
        audit(_dt(T - timedelta(days=3), 12, 0), "radu", "admin", "task.completed", "process", sorin.id,
              task="Verifică și semnează decizia de încetare", employee="Sorin Neagu", process="offboarding")
        audit(_dt(T - timedelta(days=2), 16, 40), "vlad", "manager", "leave.approved", "leave", None, employee="Bogdan Ilie", days=3)
        audit(_dt(T - timedelta(days=1), 9, 15), "daniel", "employee", "leave.requested", "leave", pend_daniel.id,
              employee="Daniel Radu", days=pend_daniel.working_days)
        audit(_dt(T - timedelta(days=1), 11, 30), "radu", "admin", "personal_data.viewed", "employee", emp["sorin"].id,
              employee="Sorin Neagu")

        # Older notifications are already read so the bell shows only fresh items
        for n in db.scalars(select(Notification)):
            n.created_at = _dt(T - timedelta(days=1), 14, 20)
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    reset_and_seed()
    print("Demo data created.")
