# Relevo

Relevo is an HR operations app for small companies. It runs onboarding, leave management and offboarding as tracked processes, does the routine work itself, and supports explicit human approvals and opt-in rules for standard annual leave. The interface supports Romanian, English and Russian.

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
| AI | Gemini API over HTTPS, with function calling and server-side permission checks |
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
- The assistant runs a tool-use loop on the Gemini generateContent API, preserving model function-call signatures. Tools are plain Python functions in `ai/tools.py` that query the database with the caller's permissions.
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
| `AI_MODE` | `auto` | `auto`: Gemini when a key is configured; `live`: attempt Gemini with a labelled fallback; `demo`: never call a model. |
| `GEMINI_API_KEY` | | Server-side Gemini API key. `GOOGLE_API_KEY` is also accepted. |
| `AI_MODEL` | `gemini-flash-latest` | Gemini model ID. Pin a specific available model for reproducible deployments. |
| `AI_TIMEOUT_SECONDS` | `60` | Timeout for one model call. |
| `SECRET_KEY` | random per start | Signs session tokens. Set it so sessions survive a restart. |
| `TOKEN_TTL_HOURS` | `12` | Session lifetime. |
| `DEMO_MODE` | `true` | Demo accounts on the login page, role switcher, demo data reset. |
| `DATABASE_URL` | `sqlite:///backend/data/relevo.db` | SQLAlchemy database URL. |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed origins for the dev server. |
| `FRONTEND_DIST` | `../frontend/dist` | Built frontend served by the backend. |

### Enabling Gemini

Copy `backend/.env.example` to `backend/.env` and set:

```dotenv
GEMINI_API_KEY=your-key
AI_MODE=auto
AI_MODEL=gemini-flash-latest
```

Restart the backend. The key is used only by the backend, in an HTTP header. No Anthropic SDK, CLI session or key is used. Every text generator and the assistant use Gemini. If a call fails, output is marked as simulated and includes an error code; configured mode alone does not prove a live request succeeded.

The transport uses the supported [Gemini generateContent REST API](https://ai.google.dev/api/generate-content), including function declarations and function responses. No additional AI SDK is required.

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

The assistant runs its own tool loop on the Gemini API because the tools read the local database with per-user permission checks and every call is logged locally.

## What is automatic and what needs a person

| Done by the system | Drafted by AI, reviewed by a person | Done or decided by a person |
|---|---|---|
| Working days and public holidays | Onboarding plan and welcome letter | Approving or rejecting leave |
| Leave balance, overlaps, team coverage, recommendation | Job description | Confirming or cancelling a hire |
| Profiles, accounts, checklists, task owners and due dates | Explanation of a leave recommendation | Confirming the end of an offboarding |
| Required documents list and template drafts | Handover plan and exit interview questions | Signing documents, REVISAL filing |
| Leave adjustment and unused leave on departure | Dashboard summary | Handing over and collecting equipment |
| Notifications, audit log, archiving after confirmation | Assistant answers and action preparation | Unsupported external systems and equipment handling |
| Calendar and balance updates, configured SMTP/Graph connections, enabled leave rules | | Exit interview |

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

- SMTP sends notifications and approved welcome emails when configured and external actions are enabled. The demo defaults to external actions disabled. Notifications exist only inside the app.
- Microsoft Graph supports calendar writes and Entra SSO groups. Direct Google Workspace, Slack and GitHub APIs, mailbox licensing, payroll and REVISAL filing are not implemented. Unmapped access tasks remain manual. E-signature supports native DocuSign or the optional adapter described below.
- Documents remain drafts until reviewed. PDF/DOCX export, PDF preview, uploads and version history are available. Signature requests and completion polling use DocuSign or a configured adapter; embedded signing is not included.
- Authentication is built for a demo: signed tokens in browser storage, no password reset, no single sign-on, no rate limiting.
- SQLite in a single file. Suitable for one office, not for concurrent heavy use.
- Leave rules cover the common Romanian cases (annual, sick, unpaid, family events, parental). Collective agreements and part-time pro-rating are not modelled.
- Live AI output depends on the configured model and account; the automated tests exercise the simulated mode and the fallback, not live calls.

## Action previews and background automation

The assistant can prepare leave requests, onboarding, offboarding, leave decisions, hiring confirmation, departure completion, document approval, departure access authorisation, and signature requests. Gemini extracts fields from the user's message or pasted offer text, resolves IDs using permitted database tools, and asks for missing fields. It cannot execute a prepared action. The UI displays a server-generated preview with a separate **Confirm and execute** button.

Previews belong to one user, expire after 30 minutes, and are revalidated at execution. A stale document or changed leave analysis requires a new preview. Confirmation and the business change commit together. Repeating the same confirmation returns the saved result without repeating the action. Pending proposals can be cancelled and survive a page refresh.

In simulated mode, a natural-language leave request works in Romanian, English or Russian with explicit dates. All action types also accept an explicit command with a JSON object, for example:

```text
/leave_request {"leave_type":"annual","start_date":"2027-01-18","end_date":"2027-01-20"}
/onboarding {"first_name":"Ioana","last_name":"Petrescu","personal_email":"ioana@example.com","position":"UX Designer","department_id":2,"manager_id":2,"start_date":"2027-01-18"}
/leave_decision {"request_id":1,"decision":"approve"}
```

Use future dates and actual IDs from your database. Commands prepare previews; they do not bypass confirmation or role checks. Simulated mode does not provide arbitrary offer extraction or general natural-language action understanding.

Managers can enable an automatic annual-leave rule in **Settings** for their direct reports. It is off by default, applies to pending requests, and has configurable maximum duration and notice. The worker recalculates balance, coverage, overlaps and warnings before each decision. Sick, unpaid and other leave types, cross-year periods, warnings and insufficient balances stay with a manager. Decisions record the authorising policy and notify both the employee and manager. The rule engine makes this decision, not Gemini.

The leave form and assistant can find three alternative periods within 60 days using the same deterministic checks. Handover plans now include actual open HR tasks and outstanding document titles/statuses from the app; unrelated project-management systems are not queried.

### Worker and operations journal

`AUTOMATION_WORKER_ENABLED=true` starts an async worker with the API. `AUTOMATION_INTERVAL_SECONDS=30` sets its interval. **Settings**, for administrators, shows connector configuration and the latest 100 jobs, supports manual execution and retries, and shows operations that need attention. Run one API worker process with SQLite. The queue is durable, but multi-process scheduling and distributed execution are not supported.

The worker issues one overdue-task reminder per task per day, to the owner and responsible managers. Notifications are also queued for email. External calls use deduplication keys, claims with five-minute leases and up to five retry attempts with backoff. Returned external IDs are saved before result verification. Jobs for cancelled or obsolete work are skipped or reconciled. No external job is reported successful merely because it was queued.

Set the **server operating-system time zone to Europe/Bucharest** for this Romanian deployment. Departure access revocation, including disabling the local Relevo account, runs at 18:00 on the last day in the server time zone. Graph events explicitly use the Bucharest time zone. A manager registering a departure authorises the schedule. If an administrator registers it, a manager must separately click **Schedule access revocation** on the process page and confirm the preview. Human completion of offboarding remains separate.

SMTP cannot guarantee exactly-once delivery. If delivery is uncertain or the worker dies while sending, the job requires an administrator to check the recipient/server logs. The administrator can confirm delivery or explicitly resend with a duplicate-risk acknowledgement. Acceptance by SMTP does not prove that the recipient read the message.

### Configure external connections

All credentials stay in `backend/.env` or server environment variables; they are never returned by the settings API. See [backend/.env.example](backend/.env.example) for every setting. External writes default to off. Configure intended company accounts, then set `EXTERNAL_ACTIONS_ENABLED=true`, restart, and retry blocked jobs from Settings. Changing this flag does not automatically retry blocked jobs.

| Connection | Settings | Implemented behaviour |
|---|---|---|
| SMTP | `SMTP_HOST`, `SMTP_PORT`, `SMTP_STARTTLS`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | Sends notifications and welcome letters. A welcome letter is queued only after both hire confirmation and document approval. Editing a document resets it to draft. One welcome delivery per hire. |
| Microsoft calendar | `GRAPH_TENANT_ID`, `GRAPH_CLIENT_ID`, `GRAPH_CLIENT_SECRET`, `GRAPH_CALENDAR_MAILBOX` | Creates/updates/removes private absence events without exposing the leave type; schedules a 09:00-09:30 welcome meeting with invitations. Reads back events to verify dates. |
| Entra SSO | Graph credentials, `GRAPH_USER_DOMAIN`, `GRAPH_ACCESS_GROUPS_JSON` | Creates a missing Entra identity, grants/removes membership in explicitly mapped SSO groups, verifies membership, disables the identity and revokes sign-in sessions at departure. No automatic re-enabling of disabled identities. |
| E-signature | `ESIGN_PROVIDER`, `DOCUSIGN_ACCOUNT_ID`, `DOCUSIGN_ACCESS_TOKEN`, `DOCUSIGN_BASE_URL`, or optional adapter settings | Sends approved text and signer details after explicit confirmation, persists the request ID, polls for completion, and correlates the source-content hash. |

Graph uses client credentials. The tenant administrator must grant application permissions appropriate to the enabled operations: calendar access, user creation/read/disable, group membership and session revocation. Scope calendar access to the intended mailbox. See the primary documentation for [calendar events](https://learn.microsoft.com/en-us/graph/api/user-post-events?view=graph-rest-1.0), [users](https://learn.microsoft.com/en-us/graph/api/user-get?view=graph-rest-1.0) and [group membership](https://learn.microsoft.com/en-us/graph/api/group-post-members?view=graph-rest-1.0).

Example group mapping: `GRAPH_ACCESS_GROUPS_JSON={"Slack":"actual-entra-group-id","GitHub":"another-group-id"}`. Configure it only for services whose access is really governed by these Entra groups. Group membership verification confirms the Entra grant, not downstream SaaS provisioning or mailbox licensing. Unsupported systems remain manual tasks. New identities use a random temporary password that is never logged or returned; IT must arrange the organisation's normal first-sign-in/password-reset process.

### Native DocuSign signing

The default `ESIGN_PROVIDER=docusign` uses DocuSign's REST API directly. Configure `DOCUSIGN_ACCOUNT_ID`, `DOCUSIGN_ACCESS_TOKEN` (a current OAuth access token with signing permission) and `DOCUSIGN_BASE_URL` (defaults to the developer account at `https://demo.docusign.net/restapi`; use your account's base URI in production). Token renewal is managed by the deployment; expired tokens stop jobs for an administrator to renew and retry.

HR selects an approved document, checks the signer name and email, and confirms a preview. Relevo submits escaped HTML of the text with a signature field, stores the envelope ID, and polls until DocuSign reports `completed`. It checks the envelope's stored source-content hash before marking signing complete. Requests use a deterministic transaction ID and reconcile that ID before creating an envelope again. DocuSign transaction IDs last seven days; an unresolved creation older than six days stops for manual reconciliation. This is a single-signer flow. It does not certify statutory filing or automatically finish a combined HR task.

The signed artifact is held by DocuSign and delivered by its signing flow; this app stores the envelope reference and receipt, not a local signed PDF. Provider APIs are documented in [request a signature](https://developers.docusign.com/docs/esign-rest-api/how-to/request-signature-email-remote/) and [envelope status](https://developers.docusign.com/docs/esign-rest-api/reference/envelopes/envelopes/get/).

### Alternative e-signature adapter contract

For a different signing service, set `ESIGN_PROVIDER=adapter` and provide the organisation's adapter. The configured HTTPS endpoint must support:

1. `POST /requests` with a bearer token and an `Idempotency-Key` header. JSON contains `document_id`, `signer_email`, `title`, and `content`. Repeated keys must return the same request. Return `{"id":"provider-request-id"}` only after saving it durably.
2. `GET /requests/{id}` with the same bearer token. Return `{"status":"pending"}` while awaiting signature, or `{"status":"signed","document_sha256":"..."}` only after the provider confirms signing. The hash is SHA-256 of the exact UTF-8 `content` submitted. The adapter must correlate the signed artifact with this content. `declined`, `expired`, and `cancelled` stop execution for review.

Polling a pending signature does not consume the retry budget. A signed response does not automatically complete a combined legal/REVISAL task; HR still verifies all parts of that task. Signature receipts are visible in the operations journal. Payroll, statutory filing, physical equipment return and the exit interview remain human tasks.

### Validation of automation

Run `backend/.venv/Scripts/python -m pytest backend/tests -q` on Windows (or `python -m pytest` from `backend` in the activated environment), and `npm --prefix frontend run build`. Tests use an isolated database, disabled background scheduling and mocked HTTP transports; no real emails, signatures, model billing or account changes occur. Live Gemini and company integrations require their real credentials and a reachable network for end-to-end verification.

## Future development

- Direct Google Workspace and Slack connectors beyond the supported Entra SSO mappings.
- Embedded signing and additional e-signature providers.
- Half-day leave, part-time contracts and leave accrual policies per contract.
- PostgreSQL and a migration tool for multi-company use.
- Single sign-on and two-factor authentication.
- Reports for payroll at month end.

## Guided demonstration and decision inbox

The login page offers **Try it in 2 minutes**. A visitor receives an independent, fictional SQLite workspace for 24 hours. The six steps use the application's real API: create and confirm a hire, request and approve leave, register a departure, and inspect the remaining human tasks. The tour switches between the manager and employee roles as needed. It does not tick off physical handover or signatures on the visitor's behalf.

Role buttons on the login page also create isolated workspaces; switching roles keeps the same workspace. The **New demonstration** button creates a fresh workspace. The administrator's demo reset affects the current workspace. Signed session capabilities bind authentication tokens to the correct database. The main database is never cloned into a public demo: the template is built from the fictional seed data.

Isolated demonstrations always use explicitly labelled simulated AI and cannot run the external automation worker or access main-database backups. The main worker never processes sandbox jobs. Sandbox files live under `DATA_DIR/demo-sessions`; expired files are cleaned when a new session is created. `DEMO_SESSION_LIMIT` defaults to 40 concurrent sessions. Use a stable `SECRET_KEY` so sessions survive server restarts. This is visitor isolation for a demo, not a multi-tenant production architecture.

**My inbox** aggregates pending leave decisions, hire/departure confirmations, accessible draft documents, actionable tasks, and policy drafts for the administrator. It respects reporting lines and task assignments. Filters show decisions, documents, tasks, policies and overdue work. Cards open the relevant process or approval queue.

Every process also shows three summaries: work already completed automatically, AI-generated drafts to review, and outstanding human tasks. These summaries are derived from actual task statuses.

## Document files and candidate import

The **Documents** tab now includes **Files and versions**. Select a document to upload a PDF, DOCX or UTF-8 TXT file, view its history, download the original attachment, preview the generated PDF, or export an editable DOCX. The process packet downloads generated PDFs plus a status manifest as ZIP. Attachments remain available in the document's version history; the generated packet does not include original attachments.

Uploads are limited to 5 MB. PDFs must have at most 30 pages and must be unencrypted; extracted text is capped at 50,000 characters. Imported draft text is limited to the editor's 20,000-character maximum. Uploading a required document marks it received, while uploading a draft returns it to draft status. Approval still requires a person. Document revisions capture content/status changes, including approvals through the assistant. Existing documents without history get their first revision when changed; uploads preserve a baseline snapshot. Access to original files, exports and history requires access to the employee, independently of being assigned a task.

PDF generation and page previews use PyMuPDF's Unicode fonts. DOCX generation uses escaped Office Open XML with explicit paragraph styles and A4 margins. Files are stored inside SQLite, so database backups include attachments and revisions. DOCX structure is tested; visual rendering in Word/LibreOffice was unavailable in the local verification environment.

On the hiring form, **Fill from a resume** prepares first name, last name and position. It never creates an employee or decides to hire someone. In live mode, Gemini receives the uploaded PDF or extracted text and returns schema-constrained proposals with evidence quotes. The server keeps only quotes found in the extracted source text and values present in those quotes; the person reviews/edits them and explicitly applies them to the form. Scanned resumes without verifiable text therefore need manual entry. Without live AI, only explicit labelled fields such as `First name: Ioana` are extracted, and the result is labelled simulated.

Database assistant tools continue to omit CNP, addresses, personal telephone numbers and personal email. Resume import explicitly sends the uploaded document to Gemini in live mode; policy Q&A sends retrieved passages. Use fictional resumes and policies for the public demonstration.

## Versioned company policies

The **Company policies** page lets the administrator upload PDF, DOCX, TXT or Markdown, assign a stable policy code, and choose visibility (all employees or HR/managers). Uploads are drafts until the administrator approves publication. A new approved version supersedes the previous version; version numbers and active versions have database uniqueness constraints.

Policy search indexes only approved versions visible to the caller. Answers include immutable version/passage references and links back to the displayed source. Previously approved versions remain readable for source references but are excluded from new answers. The main assistant's `search_policies` tool also searches these uploaded versions. Retrieval uses local keyword scoring, so the question should share terms/language with the policy; no embedding service is required.

The dedicated policy Q&A uses Gemini structured output in live mode and checks that cited IDs belong to retrieved passages. A failure or invalid citation returns the actual source excerpts labelled simulated. Sources are treated as data, not executable instructions. Publication does not silently change deterministic leave rules; changing those remains an explicit code/configuration decision.

## Server deployment and backups

The root `Dockerfile` builds React and serves it from FastAPI in one container. `compose.yaml` persists `/data` and exposes the app on `127.0.0.1:8000`, suitable for a local tunnel or reverse proxy. Docker Compose 2.24 or later supports the optional `backend/.env` file.

1. Copy `backend/.env.example` to `backend/.env` and set a stable random `SECRET_KEY` (generate one with `python -c "import secrets; print(secrets.token_hex(32))"`).
2. Keep `DEMO_MODE=true` and `EXTERNAL_ACTIONS_ENABLED=false` for the fictional public demo.
3. Run `docker compose up --build -d`, then open `http://127.0.0.1:8000`.
4. To share a locally running instance, use `cloudflared tunnel --url http://localhost:8000` after installing cloudflared. The computer and processes must remain running.

For Railway, deploy the repository's root with its Dockerfile and `railway.json`, attach a persistent volume at `/data`, set `SECRET_KEY`, `DEMO_MODE=true`, `EXTERNAL_ACTIONS_ENABLED=false`, and `TZ=Europe/Bucharest`. `DATA_DIR=/data`, the SQLite URL, and the built frontend path are set in the image. Railway supplies `PORT`; no separate frontend service is needed. Keep one instance and one Uvicorn worker for SQLite and in-process scheduling. Sleeping/free services pause scheduled jobs and backups while asleep. A public deployment has not been created by these repository changes.

`GET /api/health` checks the process; `GET /api/ready` checks database readiness and is used by container/platform health checks. Docker Compose restarts the container if its process exits. Docker's health status alone does not restart an unhealthy running process.

`BACKUP_ENABLED=true` creates a main-database snapshot on startup and every 24 hours while the process is running, retaining seven verified snapshots in `DATA_DIR/backups`. Each snapshot is copied to a temporary restore database, checked with `integrity_check` and `foreign_key_check`, and verified for required tables. Administrators in the main workspace can create/check backups from Settings. The isolated public demo cannot trigger main backups. Demo-session databases are temporary and are not part of the main backup.

Snapshots are local to the mounted disk; copy them to separate storage to cover disk loss. From `backend`, `python -m app.services.backups` creates a snapshot, and `python -m app.services.backups --verify /path/to/snapshot.sqlite` verifies a restore without changing the running database. To restore production, stop the application, retain the current database and its WAL/SHM files as a rollback copy, replace the database with the verified snapshot, then restart and check `/api/ready`.

The GitHub Actions workflow builds the frontend, runs API tests, and runs `scripts/smoke_browser.py` with Chromium on pushes and pull requests. The browser check covers the real guided workflow, uploads, PDF/DOCX downloads, candidate import, policy publication/citations, the inbox and a mobile viewport against a temporary database. To run locally with Playwright installed: `python scripts/smoke_browser.py`. The frontend must be built first; on Windows the script uses the backend virtual environment and headless Edge. Docker Compose configuration was validated locally; the container image itself still requires verification with a running Docker Engine.
