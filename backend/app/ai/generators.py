"""AI content generators: prompts for the live model plus demo templates.

Each generator receives facts that were computed from the database. The live model
turns them into prose. In demo mode a template does the same from the same facts,
so the output is still specific to the person, just less fluent, and it is labelled
as simulated in the UI.
"""

from datetime import date

from .llm import AIResult, complete

COMPANY = "Nordvia Tech SRL"

MONTHS_RO = ["ianuarie", "februarie", "martie", "aprilie", "mai", "iunie", "iulie", "august",
             "septembrie", "octombrie", "noiembrie", "decembrie"]
MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August",
             "September", "October", "November", "December"]
MONTHS_RU = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа",
             "сентября", "октября", "ноября", "декабря"]
LANGUAGE_NAME = {"ro": "Romanian", "en": "English", "ru": "Russian"}
TBD = {"ro": "[de stabilit]", "en": "[to be assigned]", "ru": "[уточнить]"}

WORK_MODE = {
    "ro": {"office": "la birou", "hybrid": "hibrid", "remote": "la distanță"},
    "en": {"office": "on-site", "hybrid": "hybrid", "remote": "remote"},
    "ru": {"office": "в офисе", "hybrid": "гибридный", "remote": "удалённо"},
}


def ru_years(n: int) -> str:
    """Russian plural for years: 1 год, 3 года, 5 лет, 21 год."""
    if n % 10 == 1 and n % 100 != 11:
        word = "год"
    elif n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        word = "года"
    else:
        word = "лет"
    return f"{n} {word}"


def fmt_date(value: date | str, lang: str) -> str:
    d = date.fromisoformat(value) if isinstance(value, str) else value
    if lang == "en":
        return f"{MONTHS_EN[d.month - 1]} {d.day}, {d.year}"
    if lang == "ru":
        return f"{d.day} {MONTHS_RU[d.month - 1]} {d.year}"
    return f"{d.day} {MONTHS_RO[d.month - 1]} {d.year}"


def base_system(lang: str) -> str:
    language = LANGUAGE_NAME.get(lang, "Romanian")
    return (
        f"You are the AI module of Relevo, the HR automation tool used by {COMPANY}, a software company in Cluj-Napoca, Romania. "
        f"Write in {language}. Use only the facts you are given; if something is missing, leave a clearly marked placeholder "
        "in square brackets instead of inventing it. Never use the em dash or en dash characters; use a plain hyphen. "
        "Write like an experienced, warm but concise HR professional: concrete, no filler, no buzzwords, no exclamation-heavy hype. "
        "You prepare drafts and recommendations. A human reviews them and makes every HR decision."
    )


def _facts_block(facts: dict) -> str:
    lines = []
    for key, value in facts.items():
        if isinstance(value, list):
            value = "; ".join(str(v) for v in value) if value else "-"
        lines.append(f"- {key}: {value if value not in (None, '') else '-'}")
    return "\n".join(lines)


# ---------------------------------------------------------------- onboarding

TRACK_GOALS = {
    "engineering": {
        "ro": ["configurarea mediului de dezvoltare și accesul la repository-uri",
               "primul pull request mic, revizuit împreună cu buddy-ul",
               "preluarea unui task de complexitate medie din sprintul curent",
               "participarea la rotația de code review și la un retro de sprint",
               "ownership pe o componentă și o prezentare tehnică scurtă pentru echipă"],
        "en": ["setting up the development environment and repository access",
               "a first small pull request, reviewed together with the buddy",
               "taking a medium-sized ticket from the current sprint",
               "joining the code review rotation and a sprint retro",
               "ownership of one component and a short tech talk for the team"],
        "ru": ["настройка среды разработки и доступ к репозиториям",
               "первый небольшой pull request, ревью вместе с наставником",
               "задача средней сложности из текущего спринта",
               "участие в ротации code review и в ретро спринта",
               "ответственность за один компонент и короткий технический доклад для команды"],
    },
    "sales": {
        "ro": ["training pe CRM și pe oferta de produse",
               "participarea ca observator la cel puțin 5 apeluri cu clienți",
               "primele campanii de prospectare, cu script validat de manager",
               "pipeline propriu cu primele oportunități calificate",
               "atingerea a 50% din ținta lunară de întâlniri"],
        "en": ["CRM and product offer training",
               "shadowing at least 5 client calls",
               "first prospecting campaigns with a manager-approved script",
               "an own pipeline with the first qualified opportunities",
               "reaching 50% of the monthly meeting target"],
        "ru": ["обучение работе с CRM и продуктовым предложением",
               "присутствие как минимум на 5 звонках с клиентами",
               "первые кампании по поиску клиентов по сценарию, согласованному с руководителем",
               "собственная воронка с первыми квалифицированными сделками",
               "50% месячного плана по встречам"],
    },
    "support": {
        "ro": ["training pe sistemul de tichete și baza de cunoștințe",
               "două zile de shadowing cu un coleg din suport",
               "rezolvarea primelor tichete de nivel 1 cu verificare",
               "lucru independent pe tura proprie, cu SLA respectat",
               "propunerea a două articole noi pentru baza de cunoștințe"],
        "en": ["ticketing system and knowledge base training",
               "two days shadowing a support colleague",
               "first level 1 tickets solved with review",
               "working an own shift independently within SLA",
               "proposing two new knowledge base articles"],
        "ru": ["обучение системе тикетов и базе знаний",
               "два дня работы в паре с коллегой из поддержки",
               "первые тикеты первой линии с проверкой",
               "самостоятельная работа в своей смене с соблюдением SLA",
               "две новые статьи для базы знаний"],
    },
    "finance": {
        "ro": ["accesul și instruirea în sistemul financiar-contabil",
               "parcurgerea procedurilor de închidere de lună",
               "pregătirea primului raport lunar sub supervizare",
               "preluarea unui flux recurent (facturare sau reconcilieri)",
               "o propunere de îmbunătățire a unui raport existent"],
        "en": ["access to and training on the finance system",
               "walking through the month-end close procedures",
               "preparing the first monthly report under supervision",
               "owning one recurring flow (invoicing or reconciliations)",
               "one improvement proposal for an existing report"],
        "ru": ["доступ к финансово-учётной системе и обучение",
               "изучение процедур закрытия месяца",
               "первый ежемесячный отчёт под контролем",
               "ответственность за один регулярный процесс (выставление счетов или сверки)",
               "предложение по улучшению одного из отчётов"],
    },
    "marketing": {
        "ro": ["prezentarea brand book-ului și a canalelor active",
               "auditul rapid al materialelor existente",
               "primul material publicat, aprobat de manager",
               "planul de conținut pentru luna următoare",
               "un raport de performanță cu concluzii proprii"],
        "en": ["brand book and active channels walkthrough",
               "a quick audit of existing materials",
               "first published piece, approved by the manager",
               "the content plan for the next month",
               "a performance report with own conclusions"],
        "ru": ["знакомство с брендбуком и активными каналами",
               "быстрый аудит существующих материалов",
               "первый опубликованный материал, согласованный с руководителем",
               "контент-план на следующий месяц",
               "отчёт об эффективности с собственными выводами"],
    },
}
TRACK_GOALS["general"] = {
    "ro": ["cunoașterea proceselor și a oamenilor cheie",
           "preluarea primelor sarcini recurente",
           "lucru independent pe fluxurile principale",
           "o propunere de îmbunătățire a unui proces",
           "evaluarea de final de perioadă de probă"],
    "en": ["learning the processes and key people",
           "taking over the first recurring tasks",
           "working independently on the main flows",
           "one process improvement proposal",
           "the end of probation review"],
    "ru": ["знакомство с процессами и ключевыми людьми",
           "первые регулярные задачи",
           "самостоятельная работа в основных процессах",
           "предложение по улучшению одного процесса",
           "оценка по итогам испытательного срока"],
}
TRACK_GOALS["admin"] = TRACK_GOALS["general"]
TRACK_GOALS["management"] = {
    "ro": ["întâlniri 1:1 cu fiecare membru al echipei",
           "înțelegerea obiectivelor și a bugetului departamentului",
           "un plan de prioritate pentru primul trimestru",
           "primele decizii de organizare a echipei",
           "prezentarea planului către conducere"],
    "en": ["1:1 meetings with every team member",
           "understanding the department goals and budget",
           "a priority plan for the first quarter",
           "first team organisation decisions",
           "presenting the plan to leadership"],
    "ru": ["встречи 1:1 с каждым членом команды",
           "понимание целей и бюджета отдела",
           "план приоритетов на первый квартал",
           "первые решения по организации команды",
           "презентация плана руководству"],
}


def _demo_onboarding_plan(f: dict, lang: str) -> str:
    g = TRACK_GOALS.get(f["track"], TRACK_GOALS["general"])[lang]
    buddy = f.get("buddy") or TBD[lang]
    if lang == "ru":
        return f"""## План адаптации: {f['name']}, {f['position']}

Первый день: {f['start_date']} | Формат работы: {f['work_mode']} | Руководитель: {f['manager']} | Наставник: {buddy}

### Неделя 1 - Знакомство
- Приветственная встреча с {f['manager']}: ожидания от роли и цели на испытательный срок.
- Инструктаж по охране труда, внутренний регламент, информирование о GDPR.
- Учётные записи готовы с первого дня: {', '.join(f['systems'])}.
- В фокусе: {g[0]}.

### Дни 8-30 - Первые результаты
- {g[1].capitalize()}.
- Еженедельная 30-минутная встреча с наставником ({buddy}).
- Разговор по итогам 30 дней с {f['manager']}.

### Дни 31-60 - Самостоятельность
- {g[2].capitalize()}.
- {g[3].capitalize()}.

### Дни 61-90 - Результат
- {g[4].capitalize()}.
- Оценка по итогам испытательного срока ({f['probation_days']} дней), её готовит руководитель.

### Контрольные точки
- День 7: короткий опрос о первых впечатлениях.
- Дни 30, 60, 90: встреча 1:1 с {f['manager']}, итоги фиксируются в Relevo.
"""
    if lang == "en":
        return f"""## Adaptation plan: {f['name']}, {f['position']}

First day: {f['start_date']} | Work mode: {f['work_mode']} | Manager: {f['manager']} | Buddy: {buddy}

### Week 1 - Orientation
- Welcome meeting with {f['manager']}: role expectations and probation goals.
- Health and safety induction, internal rules, GDPR briefing.
- Accounts ready on day one: {', '.join(f['systems'])}.
- Focus: {g[0]}.

### Days 8-30 - First contributions
- {g[1].capitalize()}.
- Weekly 30 minute check-in with {buddy}.
- Day 30 review with {f['manager']}.

### Days 31-60 - Growing autonomy
- {g[2].capitalize()}.
- {g[3].capitalize()}.

### Days 61-90 - Impact
- {g[4].capitalize()}.
- End of probation review ({f['probation_days']} days) prepared by the manager.

### Check-points
- Day 7: first impressions survey.
- Day 30, 60, 90: 1:1 with {f['manager']}, documented in Relevo.
"""
    return f"""## Plan de adaptare: {f['name']}, {f['position']}

Prima zi: {f['start_date']} | Mod de lucru: {f['work_mode']} | Manager: {f['manager']} | Buddy: {buddy}

### Săptămâna 1 - Orientare
- Întâlnire de bun venit cu {f['manager']}: așteptări de la rol și obiectivele perioadei de probă.
- Instructaj SSM și PSI, regulament intern, informare GDPR.
- Conturi gata din prima zi: {', '.join(f['systems'])}.
- Accent pe: {g[0]}.

### Zilele 8-30 - Primele contribuții
- {g[1].capitalize()}.
- Check-in săptămânal de 30 de minute cu {buddy}.
- Discuție de evaluare la 30 de zile cu {f['manager']}.

### Zilele 31-60 - Autonomie
- {g[2].capitalize()}.
- {g[3].capitalize()}.

### Zilele 61-90 - Impact
- {g[4].capitalize()}.
- Evaluarea de final de perioadă de probă ({f['probation_days']} de zile), pregătită de manager.

### Puncte de control
- Ziua 7: chestionar scurt despre primele impresii.
- Zilele 30, 60, 90: 1:1 cu {f['manager']}, notat în Relevo.
"""


async def onboarding_plan(f: dict, lang: str) -> AIResult:
    prompt = (
        "Create a personalised 90 day onboarding plan in Markdown for the new employee below. "
        "Structure: a '## ' title line, one line with first day / work mode / manager / buddy, then '### ' sections for "
        "week 1, days 8-30, days 31-60, days 61-90 and check-points, each with 2-4 bullet points that are specific to the role. "
        "Mention the accounts and equipment prepared. Keep it under 300 words.\n\nFacts:\n" + _facts_block(f)
    )
    return await complete(base_system(lang), prompt, lambda: _demo_onboarding_plan(f, lang), max_tokens=3000)


def _demo_welcome_email(f: dict, lang: str) -> str:
    buddy = f.get("buddy")
    if lang == "ru":
        where = ("Ссылку на видеовстречу пришлём по почте накануне." if f["work_mode_code"] == "remote"
                 else "Ждём тебя в 09:30 в нашем офисе: Клуж-Напока, ул. Меморандумулуй, 21.")
        buddy_line = (f"Первые недели твоим наставником будет {buddy}: к нему можно идти с любым вопросом." if buddy else "")
        return f"""Тема: Добро пожаловать в {COMPANY}, {f['first_name']}

Привет, {f['first_name']}!

Мы рады, что с {f['start_date']} ты присоединяешься к нам на позицию {f['position']} в команду «{f['department']}».

{where} Ноутбук и учётные записи ({', '.join(f['systems'])}) будут готовы к твоему приходу. {buddy_line}

Пожалуйста, пришли до первого дня документы из списка ниже, чтобы мы успели оформить договор.

Документы: {', '.join(f['documents'])}.

До встречи,
{f['manager']}
{COMPANY}"""
    if lang == "en":
        where = ("You will get a video call link by email the day before." if f["work_mode_code"] == "remote"
                 else "We expect you at 09:30 at our office, 21 Memorandumului Street, Cluj-Napoca.")
        buddy_line = f"{buddy} will be your buddy for the first weeks and the first person to ask when something is unclear." if buddy else ""
        return f"""Subject: Welcome to {COMPANY}, {f['first_name']}

Hi {f['first_name']},

We are glad you are joining us on {f['start_date']} as {f['position']} in the {f['department']} team.

{where} Your laptop and accounts ({', '.join(f['systems'])}) will be ready when you arrive. {buddy_line}

Before day one, please send us the documents listed at the end of this message, so the contract paperwork is done on time.

Documents: {', '.join(f['documents'])}.

See you soon,
{f['manager']}
{COMPANY}"""
    where = ("Cu o zi înainte vei primi pe email linkul pentru întâlnirea video." if f["work_mode_code"] == "remote"
             else "Te așteptăm la ora 09:30 la biroul nostru din str. Memorandumului 21, Cluj-Napoca.")
    buddy_line = f"{buddy} îți va fi buddy în primele săptămâni și primul om la care poți apela când ceva nu e clar." if buddy else ""
    return f"""Subiect: Bine ai venit la {COMPANY}, {f['first_name']}

Bună, {f['first_name']},

Ne bucurăm că ni te alături din {f['start_date']} ca {f['position']} în echipa {f['department']}.

{where} Laptopul și conturile tale ({', '.join(f['systems'])}) vor fi pregătite până ajungi. {buddy_line}

Te rugăm să ne trimiți înainte de prima zi documentele de mai jos, ca să pregătim contractul la timp.

Documente: {', '.join(f['documents'])}.

Pe curând,
{f['manager']}
{COMPANY}"""


async def welcome_email(f: dict, lang: str) -> AIResult:
    prompt = (
        "Write a short welcome email for the new employee below, signed by their manager. Start with a 'Subject:' "
        "line ('Subiect:' in Romanian, 'Тема:' in Russian). Mention first day, where and when to arrive (office: 09:30, "
        "21 Memorandumului Street, Cluj-Napoca; remote: a video link arrives the day before), the buddy, that accounts and "
        "equipment will be ready, and the documents to send before day one. Under 180 words, plain text.\n\nFacts:\n"
        + _facts_block(f)
    )
    return await complete(base_system(lang), prompt, lambda: _demo_welcome_email(f, lang), max_tokens=1500)


def _demo_job_description(f: dict, lang: str) -> str:
    g = TRACK_GOALS.get(f["track"], TRACK_GOALS["general"])[lang]
    if lang == "ru":
        return f"""ДОЛЖНОСТНАЯ ИНСТРУКЦИЯ (черновик)

Должность: {f['position']}
Отдел: {f['department']}
Подчиняется: {f['manager']}
Договор: {f['contract_type']} | Формат работы: {f['work_mode']}

Назначение должности
Вклад в цели команды «{f['department']}» в {COMPANY}.

Основные обязанности
- {g[1].capitalize()}.
- {g[2].capitalize()}.
- {g[3].capitalize()}.
- Соблюдение внутреннего регламента, правил охраны труда и политики защиты данных.

Испытательный срок: {f['probation_days']} дней.

[Заполняет HR: код COR, тарифный разряд, график работы.]
Черновик подготовлен Relevo. Нужны проверка HR и подписи."""
    if lang == "en":
        return f"""JOB DESCRIPTION (draft)

Position: {f['position']}
Department: {f['department']}
Reports to: {f['manager']}
Contract: {f['contract_type']} | Work mode: {f['work_mode']}

Purpose of the role
Contributes to the goals of the {f['department']} team within {COMPANY}.

Main responsibilities
- {g[1].capitalize()}.
- {g[2].capitalize()}.
- {g[3].capitalize()}.
- Follows internal rules, health and safety and data protection policies.

Probation period: {f['probation_days']} days.

[To be completed by HR: COR code, salary grade, working hours.]
Draft generated by Relevo. Requires HR review and signatures."""
    return f"""FIȘA POSTULUI (draft)

Denumirea postului: {f['position']}
Departament: {f['department']}
Subordonare: {f['manager']}
Contract: {f['contract_type']} | Mod de lucru: {f['work_mode']}

Scopul postului
Contribuie la obiectivele echipei {f['department']} din cadrul {COMPANY}.

Responsabilități principale
- {g[1].capitalize()}.
- {g[2].capitalize()}.
- {g[3].capitalize()}.
- Respectă regulamentul intern, normele SSM și politica de protecție a datelor.

Perioada de probă: {f['probation_days']} de zile.

[De completat de HR: cod COR, clasa de salarizare, programul de lucru.]
Draft generat de Relevo. Necesită verificare HR și semnături."""


async def job_description(f: dict, lang: str) -> AIResult:
    prompt = (
        "Draft a job description ('fișa postului') for the position below, as plain text with short headed sections: "
        "position, department, reports to, contract and work mode, purpose, 5-7 main responsibilities typical for the role, "
        "requirements, probation period. End with a line saying it is a draft that needs HR review and signatures. "
        "Leave COR code and salary as placeholders.\n\nFacts:\n" + _facts_block(f)
    )
    return await complete(base_system(lang), prompt, lambda: _demo_job_description(f, lang), max_tokens=2500)


# ---------------------------------------------------------------- leave

REC_LABEL = {
    "ro": {"approve": "aprobare", "review": "aprobare cu atenție / discuție cu angajatul", "reject": "respingere sau modificarea perioadei"},
    "en": {"approve": "approve", "review": "approve with care or discuss with the employee", "reject": "reject or change the dates"},
    "ru": {"approve": "одобрить", "review": "одобрить с осторожностью или обсудить с сотрудником", "reject": "отклонить или изменить даты"},
}
TYPE_LABEL = {
    "ro": {"annual": "concediu de odihnă", "sick": "concediu medical", "unpaid": "concediu fără plată",
           "family": "zile libere pentru eveniment familial", "parental": "concediu de creștere a copilului"},
    "en": {"annual": "annual leave", "sick": "sick leave", "unpaid": "unpaid leave",
           "family": "family event leave", "parental": "parental leave"},
    "ru": {"annual": "ежегодного отпуска", "sick": "больничного", "unpaid": "отпуска без сохранения зарплаты",
           "family": "дней по семейным обстоятельствам", "parental": "отпуска по уходу за ребёнком"},
}


def _demo_leave_explanation(a: dict, lang: str) -> str:
    b = a["balance"]
    cov = a["coverage"]
    first = a["employee"]["name"].split(" ")[0]
    dept = a["employee"].get(f"department_{lang}") or a["employee"]["department_en"]
    period = f"{fmt_date(a['start'], lang)} - {fmt_date(a['end'], lang)}"
    parts = []
    if lang == "ru":
        parts.append(f"Рекомендация: {REC_LABEL['ru'][a['recommendation']]}.")
        parts.append(f"{first} просит {a['working_days']} раб. дн. {TYPE_LABEL['ru'][a['leave_type']]} ({period}).")
        if a["leave_type"] == "annual":
            if b["after"] >= 0:
                parts.append(f"Доступный остаток: {b['available']} дн., после одобрения останется {b['after']}.")
            else:
                parts.append(f"Доступно только {b['available']} дн., заявка превышает остаток на {-b['after']} дн.")
        if a["overlaps"]:
            names = ", ".join(f"{o['name']} ({o['overlap_working_days']} дн., {'одобрено' if o['status'] == 'approved' else 'на рассмотрении'})" for o in a["overlaps"])
            parts.append(f"Пересечения в отделе «{dept}»: {names}.")
        else:
            parts.append(f"В отделе «{dept}» в эти дни больше никто не отсутствует.")
        if cov["shortage_days"]:
            d0 = cov["shortage_days"][0]
            parts.append(f"В {len(cov['shortage_days'])} дн. присутствие в команде опускается ниже минимума {int(cov['min_coverage'] * 100)}% "
                         f"(например, {fmt_date(d0['date'], 'ru')}: на месте {d0['present']}, нужно {d0['required']}).")
        else:
            parts.append("Присутствие в команде остаётся выше минимума отдела.")
        if a.get("manager_absent"):
            parts.append(f"Непосредственный руководитель, {a['manager_absent']}, в это время тоже отсутствует.")
        notice = next((c for c in a["checks"] if c["code"] == "notice"), None)
        if notice and notice["level"] == "warn":
            parts.append(f"Мало времени до начала: {notice['params']['working_days']} раб. дн., по правилам нужно {notice['params']['min']}.")
        parts.append("Окончательное решение принимает руководитель.")
        return " ".join(parts)
    if lang == "en":
        parts.append(f"Suggested: {REC_LABEL['en'][a['recommendation']]}.")
        parts.append(f"{first} asks for {a['working_days']} working days of {TYPE_LABEL['en'][a['leave_type']]} ({period}).")
        if a["leave_type"] == "annual":
            if b["after"] >= 0:
                parts.append(f"Available balance is {b['available']} days, {b['after']} would remain after approval.")
            else:
                parts.append(f"Only {b['available']} days are available, so the request exceeds the balance by {-b['after']} days.")
        if a["overlaps"]:
            names = ", ".join(f"{o['name']} ({o['overlap_working_days']} d, {'approved' if o['status'] == 'approved' else 'pending'})" for o in a["overlaps"])
            parts.append(f"Overlaps in {dept}: {names}.")
        else:
            parts.append(f"Nobody else in {dept} is off in this period.")
        if cov["shortage_days"]:
            d0 = cov["shortage_days"][0]
            parts.append(f"On {len(cov['shortage_days'])} day(s) the team drops below the {int(cov['min_coverage'] * 100)}% minimum "
                         f"(e.g. {fmt_date(d0['date'], 'en')}: {d0['present']} present, {d0['required']} needed).")
        else:
            parts.append("Team coverage stays above the department minimum.")
        if a.get("manager_absent"):
            parts.append(f"The direct manager, {a['manager_absent']}, is also away.")
        notice = next((c for c in a["checks"] if c["code"] == "notice"), None)
        if notice and notice["level"] == "warn":
            parts.append(f"Short notice: {notice['params']['working_days']} working days, policy asks for {notice['params']['min']}.")
        parts.append("The final decision belongs to the manager.")
        return " ".join(parts)

    parts.append(f"Recomandare: {REC_LABEL['ro'][a['recommendation']]}.")
    parts.append(f"{first} solicită {a['working_days']} zile lucrătoare de {TYPE_LABEL['ro'][a['leave_type']]} ({period}).")
    if a["leave_type"] == "annual":
        if b["after"] >= 0:
            parts.append(f"Soldul disponibil este de {b['available']} zile, iar după aprobare ar rămâne {b['after']}.")
        else:
            parts.append(f"Sunt disponibile doar {b['available']} zile, deci cererea depășește soldul cu {-b['after']} zile.")
    if a["overlaps"]:
        names = ", ".join(f"{o['name']} ({o['overlap_working_days']} z, {'aprobat' if o['status'] == 'approved' else 'în așteptare'})" for o in a["overlaps"])
        parts.append(f"Suprapuneri în {dept}: {names}.")
    else:
        parts.append(f"Nimeni altcineva din {dept} nu lipsește în această perioadă.")
    if cov["shortage_days"]:
        d0 = cov["shortage_days"][0]
        parts.append(f"În {len(cov['shortage_days'])} zi(le) echipa scade sub minimul de {int(cov['min_coverage'] * 100)}% "
                     f"(de ex. {fmt_date(d0['date'], 'ro')}: {d0['present']} prezenți, necesari {d0['required']}).")
    else:
        parts.append("Acoperirea echipei rămâne peste minimul departamentului.")
    if a.get("manager_absent"):
        parts.append(f"Managerul direct, {a['manager_absent']}, lipsește și el în acea perioadă.")
    notice = next((c for c in a["checks"] if c["code"] == "notice"), None)
    if notice and notice["level"] == "warn":
        parts.append(f"Preaviz scurt: {notice['params']['working_days']} zile lucrătoare, politica cere {notice['params']['min']}.")
    parts.append("Decizia finală aparține managerului.")
    return " ".join(parts)


def onboarding_plan_template(f: dict, lang: str) -> str:
    return _demo_onboarding_plan(f, lang)


def welcome_email_template(f: dict, lang: str) -> str:
    return _demo_welcome_email(f, lang)


def handover_plan_template(f: dict, lang: str) -> str:
    return _demo_handover_plan(f, lang)


def exit_questions_template(f: dict, lang: str) -> list[str]:
    return _demo_exit_questions(f, lang)


def leave_explanation_template(analysis: dict, lang: str) -> str:
    """The demo-mode explanation. It is deterministic, so it can be rebuilt in any interface language on read."""
    return _demo_leave_explanation(analysis, lang)


async def leave_explanation(analysis: dict, comment: str | None, lang: str) -> AIResult:
    facts = {
        "employee": analysis["employee"]["name"],
        "position": analysis["employee"]["position"],
        "department": analysis["employee"].get(f"department_{lang}") or analysis["employee"]["department_en"],
        "leave type": analysis["leave_type"],
        "period": f"{analysis['start']} to {analysis['end']}",
        "working days requested": analysis["working_days"],
        "public holidays excluded": [h["name_en"] for h in analysis["holidays"]],
        "balance available before": analysis["balance"]["available"],
        "balance after approval": analysis["balance"]["after"],
        "overlapping colleagues": [f"{o['name']} ({o['status']}, {o['overlap_working_days']} overlapping working days)" for o in analysis["overlaps"]],
        "days below minimum team coverage": [f"{d['date']}: {d['present']} present, {d['required']} required" for d in analysis["coverage"]["shortage_days"]],
        "direct manager also away": analysis.get("manager_absent") or "no",
        "rule checks": [f"{c['code']}={c['level']}" for c in analysis["checks"]],
        "rule-based recommendation": analysis["recommendation"],
        "employee comment": comment or "-",
    }
    prompt = (
        "A rule engine analysed a leave request. Explain its result to the manager in 3-5 sentences: start with the "
        "suggested action, then the reasons that matter (balance, overlaps, coverage, notice), and if there is a risk, one "
        "practical option (for example shifting dates or arranging cover). Do not contradict the rule-based recommendation "
        "and do not decide; end by noting the manager decides. Plain text, no lists.\n\nFacts:\n" + _facts_block(facts)
    )
    return await complete(base_system(lang), prompt, lambda: _demo_leave_explanation(analysis, lang), max_tokens=1200)


# ---------------------------------------------------------------- offboarding

REASON_LABEL = {
    "ro": {"resignation": "demisie", "mutual": "acordul părților", "contract_end": "expirarea contractului",
           "dismissal": "concediere", "retirement": "pensionare"},
    "en": {"resignation": "resignation", "mutual": "mutual agreement", "contract_end": "end of fixed-term contract",
           "dismissal": "dismissal", "retirement": "retirement"},
    "ru": {"resignation": "по собственному желанию", "mutual": "по соглашению сторон", "contract_end": "истечение срочного договора",
           "dismissal": "увольнение по инициативе работодателя", "retirement": "выход на пенсию"},
}


def _base_handover_plan(f: dict, lang: str) -> str:
    to = f.get("handover_to") or TBD[lang]
    resp = f["responsibilities"] or [{"ro": "activitățile curente", "en": "current work", "ru": "текущие задачи"}[lang]]
    if lang == "ru":
        lines = [f"## План передачи дел: {f['name']}", "",
                 f"Последний рабочий день: {f['last_day']} | Принимает: {to} | Осталось рабочих дней: {f['days_left']}", "",
                 "### Что передаётся"]
        lines += [f"- {r}: вводная сессия с {to}, затем {to} ведёт работу сам, {f['first_name']} наблюдает." for r in resp]
        lines += ["", "### График",
                  f"- Первая треть срока: список текущих задач, ответственных и сроков; документация открыта для {to}.",
                  f"- Середина срока: {to} ведёт работу, {f['first_name']} проверяет.",
                  f"- Последние 2 дня: финальная проверка с {f['manager']}, возврат оборудования, отключение доступа {f['last_day']}."]
        return "\n".join(lines)
    if lang == "en":
        lines = [f"## Handover plan: {f['name']}", "",
                 f"Last working day: {f['last_day']} | Takes over: {to} | Working days left: {f['days_left']}", "",
                 "### What is handed over"]
        lines += [f"- {r}: walkthrough session with {to}, then {to} runs it with {f['first_name']} watching." for r in resp]
        lines += ["", "### Timeline",
                  f"- First third of the notice period: list open work, owners and deadlines; share documentation with {to}.",
                  f"- Middle: {to} takes the lead, {f['first_name']} reviews.",
                  f"- Last 2 days: final check with {f['manager']}, equipment return, access removal on {f['last_day']}."]
        return "\n".join(lines)
    lines = [f"## Plan de predare: {f['name']}", "",
             f"Ultima zi de lucru: {f['last_day']} | Preia: {to} | Zile lucrătoare rămase: {f['days_left']}", "",
             "### Ce se predă"]
    lines += [f"- {r}: sesiune de prezentare cu {to}, apoi {to} preia activitatea, cu {f['first_name']} în rol de observator." for r in resp]
    lines += ["", "### Calendar",
              f"- Prima treime a preavizului: lista lucrurilor în curs, responsabili și termene; documentația se partajează cu {to}.",
              f"- Mijlocul perioadei: {to} conduce activitatea, {f['first_name']} verifică.",
              f"- Ultimele 2 zile: verificare finală cu {f['manager']}, predarea echipamentului, dezactivarea accesului pe {f['last_day']}."]
    return "\n".join(lines)


def _demo_handover_plan(f: dict, lang: str) -> str:
    text = _base_handover_plan(f, lang)
    open_work = f.get("open_work", [])
    documents = f.get("documents_to_review", [])
    if open_work or documents:
        heading = {"ro": "Obligații deschise din aplicație", "en": "Open obligations from the app", "ru": "Незакрытые обязательства из приложения"}[lang]
        text += "\n\n### " + heading + "\n"
        text += "\n".join(f"- #{t['task_id']}: {t['title']} ({t['due_date']})" for t in open_work)
        text += "\n" + "\n".join(f"- {d['title']}: {d['status']}" for d in documents)
    return text


async def handover_plan(f: dict, lang: str) -> AIResult:
    prompt = (
        "Write a handover plan in Markdown for an employee who is leaving. A '## ' title, one line with last day / who takes "
        "over / working days left, a '### ' section listing each responsibility with how it is handed over, and a '### ' "
        "timeline section with 3-4 bullets fitted to the days left. Include actual open_work task IDs and outstanding "
        "documents_to_review, and identify unresolved handover obligations. Do not claim a task is completed. "
        "Under 350 words.\n\nFacts:\n" + _facts_block(f)
    )
    return await complete(base_system(lang), prompt, lambda: _demo_handover_plan(f, lang), max_tokens=2500)


def _demo_exit_questions(f: dict, lang: str) -> list[str]:
    if lang == "ru":
        q = [f"Что повлияло на решение уйти из {COMPANY} именно сейчас?",
             f"Что вам больше всего нравилось в работе на позиции {f['position']}?",
             f"Как бы вы описали работу с {f['manager']} и с командой «{f['department']}»?",
             "Могло ли что-то изменить ваше решение?",
             "Хватало ли вам инструментов, обучения и информации, чтобы хорошо делать свою работу?",
             "Что нам стоит изменить в том, как мы встречаем и поддерживаем новых коллег?",
             f"Что должен знать {f.get('handover_to') or 'ваш преемник'}, чего нет ни в одной документации?",
             "Порекомендовали бы вы нас как работодателя знакомым? Почему?"]
        if f["tenure_years"] >= 5:
            q.insert(2, f"Как за {ru_years(f['tenure_years'])} у нас изменилась ваша роль и устраивали ли вас эти изменения?")
        return q
    if lang == "en":
        q = [f"What made you decide to leave {COMPANY} at this point?",
             f"What did you enjoy most about working as {f['position']}?",
             f"How would you describe your collaboration with {f['manager']} and with the {f['department']} team?",
             "Was there anything that could have changed your decision?",
             "Did you have the tools, training and information you needed to do your job well?",
             "What should we change in how we onboard and support new colleagues?",
             f"What should the person taking over ({f.get('handover_to') or 'your successor'}) know that is not written down anywhere?",
             "Would you recommend us as an employer to a friend? Why or why not?"]
        if f["tenure_years"] >= 5:
            q.insert(2, f"After {f['tenure_years']} years with us, how did your role change, and did that change feel right?")
        return q
    q = [f"Ce te-a determinat să pleci de la {COMPANY} în acest moment?",
         f"Ce ți-a plăcut cel mai mult în rolul de {f['position']}?",
         f"Cum ai descrie colaborarea cu {f['manager']} și cu echipa {f['department']}?",
         "A existat ceva care ți-ar fi putut schimba decizia?",
         "Ai avut instrumentele, instruirea și informațiile necesare ca să îți faci bine treaba?",
         "Ce ar trebui să schimbăm în felul în care primim și sprijinim colegii noi?",
         f"Ce ar trebui să știe {f.get('handover_to') or 'persoana care te preia'} și nu este scris nicăieri?",
         "Ne-ai recomanda ca angajator unui prieten? De ce?"]
    if f["tenure_years"] >= 5:
        q.insert(2, f"După {f['tenure_years']} ani la noi, cum s-a schimbat rolul tău și ți s-a părut potrivită schimbarea?")
    return q


async def exit_questions(f: dict, lang: str) -> tuple[list[str], AIResult]:
    prompt = (
        "Write 7-9 exit interview questions for the employee below. Tailor some of them to the role, the tenure and the "
        "reason for leaving. Output exactly one question per line, no numbering, no bullets, no extra text.\n\nFacts:\n"
        + _facts_block(f)
    )
    demo_list = _demo_exit_questions(f, lang)
    result = await complete(base_system(lang), prompt, lambda: "\n".join(demo_list), max_tokens=1500)
    questions = [line.strip(" -*0123456789.)\t") for line in result.text.splitlines()]
    questions = [q for q in questions if len(q) > 10]
    return (questions or demo_list), result


# ---------------------------------------------------------------- dashboard brief


def _demo_brief(insights: list[dict], lang: str) -> str:
    if not insights:
        return {"ro": "Nu am găsit riscuri în datele curente. Procesele sunt în grafic.",
                "en": "No risks found in the current data. Processes are on track.",
                "ru": "В текущих данных рисков не найдено. Процессы идут по плану."}[lang]
    top = insights[:3]
    intro = {"ro": "Priorități pentru azi:", "en": "Priorities for today:", "ru": "Приоритеты на сегодня:"}[lang]
    lines = [intro] + [f"{i + 1}. {item['text_' + lang]}" for i, item in enumerate(top)]
    return "\n".join(lines)


async def dashboard_brief(insights: list[dict], lang: str) -> AIResult:
    facts = {"insights found by the rule engine": [i["text_en"] for i in insights]}
    prompt = (
        "Turn the insights below into a short priority brief for the manager: one intro line, then at most 4 numbered lines, "
        "most urgent first, each with a concrete next step. Use only these insights.\n\nFacts:\n" + _facts_block(facts)
    )
    return await complete(base_system(lang), prompt, lambda: _demo_brief(insights, lang), max_tokens=1200)
