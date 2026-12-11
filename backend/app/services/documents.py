"""Fill-in-the-blanks document templates (pure automation, no AI)."""

from datetime import date

from ..ai.generators import COMPANY, REASON_LABEL, fmt_date

LEGAL_BASIS = {
    "resignation": "art. 81 din Codul Muncii (demisie)",
    "mutual": "art. 55 lit. b) din Codul Muncii (acordul părților)",
    "contract_end": "art. 56 alin. (1) lit. i) din Codul Muncii (expirarea termenului)",
    "dismissal": "art. 61 / art. 65 din Codul Muncii (concediere) [de verificat de consilierul juridic]",
    "retirement": "art. 56 alin. (1) lit. c) din Codul Muncii (pensionare)",
}


def nda(employee, start: date) -> str:
    return f"""ACORD DE CONFIDENȚIALITATE (draft)

Încheiat între {COMPANY}, cu sediul în Cluj-Napoca, str. Memorandumului 21, denumită „Angajatorul”,
și {employee.full_name}, angajat(ă) pe postul de {employee.position}, denumit(ă) „Salariatul”.

1. Salariatul păstrează confidențialitatea informațiilor despre clienți, produse, cod sursă,
   date financiare și date personale la care are acces începând cu {fmt_date(start, 'ro')}.
2. Obligația se menține pe durata contractului și 2 ani după încetarea acestuia.
3. Datele personale sunt prelucrate conform Regulamentului (UE) 2016/679 (GDPR).

Angajator: ______________________     Salariat: ______________________
Data: {fmt_date(start, 'ro')}

Document generat automat din șablon. Necesită verificare juridică înainte de semnare."""


def contract_datasheet(employee, department, manager_name: str, start: date, probation: int) -> str:
    return f"""FIȘĂ DE DATE PENTRU CONTRACTUL INDIVIDUAL DE MUNCĂ

Angajator: {COMPANY}
Salariat: {employee.full_name}
Funcția: {employee.position}
Departament: {department.name_ro}
Șef direct: {manager_name}
Data începerii activității: {fmt_date(start, 'ro')}
Tip contract: {"durată nedeterminată" if employee.contract_type == "permanent" else "durată determinată" if employee.contract_type == "fixed_term" else "internship"}
Mod de lucru: {employee.work_mode}
Perioadă de probă: {probation} de zile
Concediu de odihnă anual: {employee.annual_leave_days} zile lucrătoare

[De completat de HR: salariul de bază, cod COR, durata timpului de muncă]
Transmitere în REVISAL: cel târziu cu o zi lucrătoare înainte de începerea activității."""


def termination_decision(employee, last_day: date, reason: str, number: int) -> str:
    return f"""DECIZIA NR. {number} / {fmt_date(date.today(), 'ro')}
privind încetarea contractului individual de muncă (draft)

{COMPANY}, prin reprezentantul legal, având în vedere {LEGAL_BASIS.get(reason, '[temei legal]')},

DECIDE:

Art. 1. Contractul individual de muncă al dlui/dnei {employee.full_name}, încadrat(ă) pe funcția de
{employee.position}, încetează la data de {fmt_date(last_day, 'ro')}, motivul: {REASON_LABEL['ro'].get(reason, reason)}.
Art. 2. Se vor achita drepturile salariale cuvenite până la data încetării, inclusiv compensarea
zilelor de concediu de odihnă neefectuate.
Art. 3. Prezenta decizie se comunică salariatului și se înregistrează în REVISAL.

Director General: ______________________

Draft generat automat din șablon. Temeiul legal se verifică de HR sau de consilierul juridic."""


def handover_protocol(employee, equipment: list, handover_name: str, last_day: date) -> str:
    rows = "\n".join(f"  {i + 1}. {e.name} - serie {e.serial}" for i, e in enumerate(equipment)) or "  (niciun echipament înregistrat)"
    return f"""PROCES-VERBAL DE PREDARE-PRIMIRE (draft)

Data: {fmt_date(last_day, 'ro')}
Predă: {employee.full_name}, {employee.position}
Primește: {handover_name} / Departamentul IT

Echipamente predate:
{rows}

Responsabilități predate conform planului de predare din Relevo.

Am predat: ______________________     Am primit: ______________________"""


def service_certificate(employee, last_day: date) -> str:
    return f"""ADEVERINȚĂ (draft)

Prin prezenta se adeverește că dl/dna {employee.full_name} a fost angajat(ă) al/a {COMPANY}
în perioada {fmt_date(employee.hire_date, 'ro')} - {fmt_date(last_day, 'ro')}, pe funcția de {employee.position},
cu contract individual de muncă cu normă întreagă.

Se eliberează la cererea salariatului, conform art. 34 alin. (5) din Codul Muncii.

Director General: ______________________"""
