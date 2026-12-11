"""Role-based templates used by the onboarding and offboarding automation."""

import unicodedata

DEPARTMENT_TRACK = {
    "ENG": "engineering",
    "SALES": "sales",
    "SUP": "support",
    "FIN": "finance",
    "MKT": "marketing",
    "MGMT": "management",
    "ADM": "admin",
}

COMMON_SYSTEMS = ["Google Workspace", "Slack", "Relevo HR"]
TRACK_SYSTEMS = {
    "engineering": ["GitHub", "Jira", "VPN"],
    "sales": ["HubSpot CRM"],
    "support": ["Zendesk", "Jira"],
    "finance": ["ERP Financiar", "Internet banking"],
    "marketing": ["HubSpot Marketing", "Figma"],
    "management": ["Jira", "Rapoarte BI"],
    "admin": ["Consolă administrare IT"],
    "general": [],
}


def systems_for(track: str) -> list[str]:
    return COMMON_SYSTEMS + TRACK_SYSTEMS.get(track, [])


def equipment_for(track: str, work_mode: str) -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    items.append(("laptop", 'MacBook Pro 14"' if track == "engineering" else "Lenovo ThinkPad T14"))
    if track in ("engineering", "finance", "marketing"):
        items.append(("monitor", 'Monitor Dell 27"'))
    if track == "sales":
        items.append(("phone", "Telefon de serviciu Samsung A55"))
    if track == "support":
        items.append(("headset", "Căști Jabra Evolve2"))
    if work_mode != "remote":
        items.append(("badge", "Card de acces birou"))
    return items


REQUIRED_DOCUMENTS = [
    ("id_copy", "Copie act de identitate", "Copy of ID card", "Копия удостоверения личности"),
    ("diploma", "Diplomă de studii", "Education diploma", "Диплом об образовании"),
    ("medical", "Fișă de aptitudini (medicina muncii)", "Occupational health certificate", "Медицинское заключение о профпригодности"),
    ("bank", "Extras de cont pentru plata salariului", "Bank account statement for salary", "Банковские реквизиты для зарплаты"),
    ("dependants", "Declarație privind persoanele în întreținere", "Dependants tax statement", "Декларация об иждивенцах"),
    ("gdpr", "Acord privind prelucrarea datelor personale", "Personal data processing consent", "Согласие на обработку персональных данных"),
]

TRACK_FIRST_WEEK = {
    "engineering": [("Configurează mediul de dezvoltare local", "Set up the local development environment", "Настроить локальную среду разработки", "employee"),
                    ("Primul pull request, revizuit cu buddy-ul", "First pull request, reviewed with the buddy", "Первый pull request, ревью вместе с наставником", "buddy")],
    "sales": [("Training CRM și oferta de produse", "CRM and product offer training", "Обучение работе с CRM и продуктовым предложением", "buddy"),
              ("Participă ca observator la 3 apeluri cu clienți", "Shadow 3 client calls", "Присутствовать на 3 звонках с клиентами", "employee")],
    "support": [("Training Zendesk și baza de cunoștințe", "Zendesk and knowledge base training", "Обучение Zendesk и базе знаний", "buddy"),
                ("Două zile de shadowing cu un coleg din suport", "Two days shadowing a support colleague", "Два дня работы в паре с коллегой из поддержки", "employee")],
    "finance": [("Training în sistemul financiar-contabil", "Finance system training", "Обучение финансово-учётной системе", "buddy"),
                ("Parcurge procedurile de închidere de lună", "Go through the month-end close procedures", "Изучить процедуры закрытия месяца", "employee")],
    "marketing": [("Prezentarea brand book-ului și a canalelor", "Brand book and channels walkthrough", "Знакомство с брендбуком и каналами", "buddy"),
                  ("Audit rapid al materialelor existente", "Quick audit of existing materials", "Быстрый аудит существующих материалов", "employee")],
    "management": [("Întâlniri 1:1 cu fiecare membru al echipei", "1:1 meetings with every team member", "Встречи 1:1 с каждым членом команды", "employee"),
                   ("Revizuirea bugetului și a obiectivelor departamentului", "Review department budget and goals", "Разбор бюджета и целей отдела", "manager")],
    "admin": [("Prezentarea proceselor administrative", "Walkthrough of administrative processes", "Знакомство с административными процессами", "buddy"),
              ("Preia primele sarcini recurente", "Take over the first recurring tasks", "Принять первые регулярные задачи", "employee")],
}
TRACK_FIRST_WEEK["general"] = TRACK_FIRST_WEEK["admin"]

PROBATION_DAYS = {"management": 120}


def probation_days(track: str) -> int:
    return PROBATION_DAYS.get(track, 90)


def slug(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return "".join(ch for ch in normalized.lower() if ch.isalnum() or ch in "-.")


def strip_accents(text: str) -> str:
    # Drops diacritics only (ș -> s, й -> и), so Cyrillic text stays searchable.
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).lower()
