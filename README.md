# Relevo

Relevo is an HR operations app for small companies. It runs onboarding, leave management and offboarding as tracked processes, does the routine work itself, and leaves every decision about people to a person. The interface is in Romanian, with English as a second language.

The demo company is Nordvia Tech SRL, a fictional 20-person software firm in Cluj-Napoca.

## The business problem

The company's only HR specialist is going on maternity leave. Her work does not stop: people are hired and leave, leave requests arrive every week, documents must be prepared and tracked. Without her, managers would have to rebuild checklists from memory, count working days by hand and find out about scheduling conflicts after the fact.

Relevo takes over the parts of that job that follow rules, prepares drafts for the parts that need writing, and makes the remaining human steps visible, assigned and dated. Managers keep the decisions: hiring confirmations, leave approvals and closing an offboarding.

## Features

**Dashboard**
- Counts of active employees, people on leave today, pending decisions, new hires and departures in progress.
- Month timeline of approved and pending leave, grouped by department, with weekends and Romanian public holidays marked.
- Recommendations computed by rules: requests waiting for days, days when a department drops below its minimum presence, overdue onboarding tasks, departures with open tasks, employees with many unused leave days before year end.
- Optional AI summary of the situation, generated on request.
- Charts: who executes process steps (system, AI, person), headcount by department, approved leave days by type, approval rate and average time to a decision. Each chart has a table view.
- Recent activity feed.

**Leave management**
- Request form with a live check while the employee fills it in.
- Automatic analysis: working days (weekends and public holidays excluded, Orthodox Easter computed), balance including pro-rata entitlement and carried-over days, notice period, overlaps with colleagues in the same department, day-by-day team presence against the department minimum, whether the direct manager is away, limits for special leave types.
- Recommendation (approve, review carefully, reject) with the reasons listed, plus an explanation for the manager written by AI.
- Approval queue for managers; rejection requires a reason. The analysis is recalculated when the manager opens the queue, so it reflects decisions taken since the request was filed.
- After a decision: balance and calendar update, the employee is notified, the action is logged.
- Employees can withdraw pending requests.

**Onboarding**
- HR or a manager enters the new person once. Relevo creates the employee profile and an inactive account, a checklist based on department and role (before day one, day one, first week, first month), equipment and system accounts for IT, the list of required documents, and filled-in NDA and contract data sheet drafts.
- AI drafts a personalised 90-day plan, a welcome letter and a job description.
- Tasks have owners (HR, IT, manager, buddy, the new employee) and due dates; overdue tasks are flagged.
- The direct manager confirms the hire. Until then, manual tasks are locked and the account stays inactive. Confirmation activates the account and notifies task owners.
- The process closes by itself when every task is done, and the employee becomes active.

**Offboarding**
- The manager records the last day, reason and who takes over. Relevo cancels or shortens leave after the last day, calculates unused leave to be paid out, and moves the person's open tasks to the receiver.
- Checklist for documents, handover, equipment return, access revocation and wrap-up.
- Template drafts: termination decision, handover protocol, employment certificate. AI drafts a handover plan and exit interview questions.
- When every task is ticked, the manager confirms completion. Only then is the employee archived, remaining access revoked, equipment marked as returned, the account disabled and direct reports moved to the next manager.

**HR assistant**
- Chat that answers from the company database through a fixed set of tools: employee search, profile, leave balance, leave requests, leave analysis, who is absent, scheduling conflicts, processes, process details, policies, HR overview.
- Each tool checks the caller's role, so an employee cannot see what the assistant would show a manager. Personal identifiers are never passed to the model.
- Every answer lists the data sources it used and whether it came from the live model or the simulated mode.

**Other**
- Three roles: administrator, manager, employee. In demo mode the role can be switched from the top bar.
- Personal data (CNP, address, phone, personal email) is masked for everyone except the person and the administrator. Unmasking by the administrator is written to the audit log. Sick and parental leave show as "absence" to people who are not the employee's managers.
- Audit log of every action, with filters (administrator only).
- In-app notifications.
- Light and dark theme, Romanian and English, responsive layout.
- Server-side validation (names, email, phone, CNP checksum, date ranges) with field-level messages.

## Technologies

| Layer | Stack |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, React Router, Lucide icons |
| Backend | Python, FastAPI, SQLAlchemy 2, Pydantic 2 |
| Database | SQLite |
| AI | Claude via the official Anthropic Python SDK (Messages API with tool use) |
| Tests | pytest with FastAPI's test client |

## Architecture

```
Browser (React SPA)
   |  JSON over /api, bearer token
   v
FastAPI
   routers/        HTTP layer: auth, permissions, validation
   services/       business rules: working days, leave analysis, process engine, insights, document templates
   ai/             model client, text generators, assistant with database tools
   models.py       SQLAlchemy models
   |
   v
SQLite (backend/data/relevo.db)
```

- Rules live in `services/` and run without AI: every number the user sees (days, balances, coverage, progress) is computed in code.
- `ai/llm.py` is the only place that calls the model. If no credentials are configured, if the call fails or the model declines, it returns a template text built from the same data and labels it as simulated.
- The assistant runs a tool-use loop on the Messages API. Tools are plain Python functions in `ai/tools.py` that query the database with the caller's permissions.
- In development, Vite serves the frontend and proxies `/api` to the backend. After `npm run build`, the backend also serves the built frontend, so a single process is enough.

### Data model

`Department`, `Employee`, `User`, `LeaveRequest`, `Process` (onboarding or offboarding), `Task`, `Document`, `Equipment`, `SystemAccess`, `Policy`, `AuditLog`, `Notification`.

Every task has an executor: `auto` (done by the system in the database), `ai` (a draft produced by AI, reviewed by a person) or `human` (a person does it, the system tracks it).

## Directory structure

```
backend/
  app/
    main.py            app setup, error handlers, static frontend
    config.py          settings from environment variables
    models.py          database models
    schemas.py         request validation
    serializers.py     JSON output and privacy masking
    security.py        passwords, tokens, role and reporting-line checks
    activity.py        audit log and notifications
    seed.py            demo data
    routers/           auth, core (dashboard, employees, audit, notifications), leave, processes
    services/          workdays, leave, processes, insights, documents, catalog
    ai/                llm, generators, tools, assistant
  tests/               end-to-end API tests
  requirements.txt
  .env.example
frontend/
  src/
    pages/             one file per screen
    components/        layout, UI kit, charts, leave timeline, leave analysis
    lib/               API client, auth, i18n dictionary, formatting, types
README.md
DEMO.md                video script and Romanian voiceover
```

## Installation and running

Requirements: Python 3 and Node.js. The project was developed and tested with Python 3.14 and Node.js 24.

### 1. Backend

macOS or Linux:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --port 8000
```

Windows (PowerShell or Command Prompt):

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

On first start the database is created in `backend/data/relevo.db` and filled with demo data. Without AI credentials the backend starts in simulated AI mode and says so in the log.

### 2. Frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

### Single-process alternative

```bash
cd frontend
npm install
npm run build
```

Then start only the backend as above and open http://127.0.0.1:8000. The backend serves the built files from `frontend/dist`.

## Environment variables

All are optional. Copy `backend/.env.example` to `backend/.env` to set them; empty values fall back to the defaults.

| Variable | Default | Purpose |
|---|---|---|
| `AI_MODE` | `auto` | `auto`: live model if `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` is set, otherwise simulated. `live`: always call the API, with credentials resolved by the SDK. `demo`: never call the API. |
| `ANTHROPIC_API_KEY` | | Claude API key. |
| `AI_MODEL` | `claude-opus-5-5` | Model id. |
| `AI_EFFORT` | `low` | Effort level sent to the model (`low`, `medium`, `high`). |
| `AI_TIMEOUT_SECONDS` | `60` | Timeout for one model call. |
| `SECRET_KEY` | random per start | Signs session tokens. Set it so sessions survive a restart. |
| `TOKEN_TTL_HOURS` | `12` | Session lifetime. |
| `DEMO_MODE` | `true` | Demo accounts on the login page, role switcher, demo data reset. |
| `DATABASE_URL` | `sqlite:///backend/data/relevo.db` | SQLAlchemy database URL. |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed origins for the dev server. |
| `FRONTEND_DIST` | `../frontend/dist` | Built frontend served by the backend. |

### Enabling live AI

The simplest way on your own machine is to sign in with the Anthropic CLI (a Claude Console account) and run in live mode:

```bash
ant auth login
# then in backend/.env
AI_MODE=live
```

Alternatively, put an API key in `backend/.env`:

```
ANTHROPIC_API_KEY=your-key
```

Restart the backend. The sidebar badge changes from "AI simulat (demo)" to "AI live".

If you work in Claude Code and it warns that its own `/login` is expiring or has ended, run `/login` there before going on. Otherwise Claude Code can switch to the CLI sign-in above without asking, which sends the conversation so far to the Console organization and bills it there.

## Demo accounts

On the login page each demo account opens with one click. The password for every account is `demo1234`.

| Role | Email | Person |
|---|---|---|
| Administrator | admin@nordvia.demo | Radu Ionescu, IT and Systems Administrator (covers HR tasks during the leave) |
| Manager | manager@nordvia.demo | Alexandra Stan, General Manager (top of the reporting line) |
| Employee | angajat@nordvia.demo | Mihai Popa, Backend Developer |
| Manager | vlad.georgescu@nordvia.demo | Vlad Georgescu, Head of Engineering (sees only his team) |

Every other employee has an employee account at `firstname.lastname@nordvia.demo`.

The demo data includes 20 people in 7 departments, leave history for the year, three pending requests (one clean, two with conflicts), a sick leave and a parental leave in progress, an onboarding in progress, a hire waiting for confirmation, an offboarding in progress and a completed one. Dates are relative to the day the database is created, so the scenario stays current. The administrator can restore it from Settings.

## The three HR processes

### Onboarding
1. HR or a manager fills in the new hire form.
2. The system creates the profile, the inactive account, the checklist, equipment and access items, the document list and the template drafts. AI writes the adaptation plan, welcome letter and job description.
3. The direct manager reviews and confirms the hire, or cancels it.
4. Owners tick off their tasks. Equipment and access items change state with their tasks.
5. When the last task is done, the process closes and the employee becomes active.

### Leave
1. The employee picks the type and dates and sees the analysis before sending.
2. The system stores the request with its analysis, the AI writes an explanation, and the managers in the reporting line are notified.
3. A manager approves or rejects (with a reason). The analysis is recalculated at that moment.
4. Balance and calendar update; the employee is notified.

### Offboarding
1. The manager records the departure.
2. The system adjusts future leave, computes unused leave, reassigns open tasks, builds the checklist and drafts the documents. AI writes the handover plan and exit interview questions.
3. Owners complete documents, handover, equipment return and access revocation.
4. When all tasks are done, the manager confirms. The employee is archived and the account disabled.

## How AI is used

AI is used for language, not for decisions or numbers.

- **Generation**: adaptation plans, welcome letters, job descriptions, handover plans, exit interview questions, the explanation attached to a leave recommendation, and the dashboard summary. Prompts contain only facts from the database, and the model is told not to invent missing details but to leave them as placeholders in square brackets.
- **Assistant**: the model chooses which database tools to call and writes the answer. Tool results are filtered by the caller's role before the model sees them.
- **Safeguards**: the recommendation for a leave request comes from rules, not from the model. Every AI text is labelled as live or simulated. Generated documents are drafts that a person approves. AI output is cleaned of long dashes, per the project's style rule.
- **Simulated mode**: without credentials, the same functions produce template texts from the same data, so every screen works and is clearly labelled.

The assistant runs its own tool loop on the Messages API because the tools read the local database with per-user permission checks and every call is logged locally.

## What is automatic and what needs a person

| Done by the system | Drafted by AI, reviewed by a person | Done or decided by a person |
|---|---|---|
| Working days and public holidays | Onboarding plan and welcome letter | Approving or rejecting leave |
| Leave balance, overlaps, team coverage, recommendation | Job description | Confirming or cancelling a hire |
| Profiles, accounts, checklists, task owners and due dates | Explanation of a leave recommendation | Confirming the end of an offboarding |
| Required documents list and template drafts | Handover plan and exit interview questions | Signing documents, REVISAL filing |
| Leave adjustment and unused leave on departure | Dashboard summary | Handing over and collecting equipment |
| Notifications, audit log, archiving after confirmation | Assistant answers | Creating and revoking accounts in external systems |
| Calendar and balance updates after a decision | | Exit interview |

In the app, every task carries one of these three labels.

## Testing

Automated tests cover the API flows end to end: login and roles, privacy masking and audited unmasking, the full leave cycle, rejection rules and conflict detection, a manager's scope, leave validation, the full onboarding cycle, hiring scope, the full offboarding cycle including archived login being refused and future leave being cancelled, the dashboard and assistant in simulated mode, demo reset permissions, and the fallback from live to simulated AI when the model cannot be reached.

```bash
cd backend
source .venv/bin/activate        # Windows: .venv\Scripts\python -m pytest
python -m pytest
```

Tests use a temporary database and simulated AI, so they need no credentials and do not touch `backend/data`.

Frontend type check and production build:

```bash
cd frontend
npm run build
```

Manual check of the three flows (about five minutes):
1. Sign in as Employee, open Concedii, choose dates in January and submit.
2. Switch to Manager from the top bar, open Concedii, tab "De aprobat", approve the request, then check the Calendar tab.
3. Open Onboarding, "Angajare nouă", fill in the form, submit, then confirm the hire on the process page.
4. Open Offboarding, the process for Sorin Neagu, use "Bifează tot ce îți aparține" on each phase, then confirm completion.

## Limitations

- Emails are not sent. The welcome letter can be copied or opened in the local mail client; sending needs an SMTP server that the demo does not configure. Notifications exist only inside the app.
- No integration with external systems (Google Workspace, REVISAL, payroll, e-signature). Tasks for these are tracked, not executed.
- Documents are text drafts. There is no PDF export or signature flow.
- Authentication is built for a demo: signed tokens in browser storage, no password reset, no single sign-on, no rate limiting.
- SQLite in a single file. Suitable for one office, not for concurrent heavy use.
- Leave rules cover the common Romanian cases (annual, sick, unpaid, family events, parental). Collective agreements and part-time pro-rating are not modelled.
- Live AI output depends on the configured model and account; the automated tests exercise the simulated mode and the fallback, not live calls.

## Future development

- Email delivery through SMTP and calendar invitations for first-day meetings.
- Connectors for Google Workspace and Slack, so access tasks can run automatically.
- PDF export and e-signature for contracts and termination documents.
- Half-day leave, part-time contracts and leave accrual policies per contract.
- PostgreSQL and a migration tool for multi-company use.
- Single sign-on and two-factor authentication.
- Reports for payroll at month end.
