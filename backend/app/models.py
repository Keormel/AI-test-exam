"""ORM models. One SQLite database holds all HR data, the audit trail and notifications."""

import json
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, LargeBinary, UniqueConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def now() -> datetime:
    return datetime.now().replace(microsecond=0)


class Department(Base):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True)
    name_ro: Mapped[str] = mapped_column(String(80))
    name_en: Mapped[str] = mapped_column(String(80))
    name_ru: Mapped[str] = mapped_column(String(80), default="")
    # Minimum share of the team that must be present on any working day.
    min_coverage: Mapped[float] = mapped_column(Float, default=0.5)
    head_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # employee id of the department head


class Employee(Base):
    __tablename__ = "employees"

    id: Mapped[int] = mapped_column(primary_key=True)
    first_name: Mapped[str] = mapped_column(String(60))
    last_name: Mapped[str] = mapped_column(String(60))
    email: Mapped[str] = mapped_column(String(120), unique=True)
    personal_email: Mapped[str | None] = mapped_column(String(120))
    phone: Mapped[str | None] = mapped_column(String(30))
    personal_id: Mapped[str | None] = mapped_column(String(20))  # CNP - sensitive
    address: Mapped[str | None] = mapped_column(String(200))  # sensitive
    birth_date: Mapped[date | None] = mapped_column(Date)
    position: Mapped[str] = mapped_column(String(100))
    track: Mapped[str] = mapped_column(String(20), default="general")
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))
    manager_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"), nullable=True)
    hire_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="active")  # onboarding|active|offboarding|archived
    work_mode: Mapped[str] = mapped_column(String(10), default="hybrid")  # office|hybrid|remote
    contract_type: Mapped[str] = mapped_column(String(20), default="permanent")
    annual_leave_days: Mapped[int] = mapped_column(Integer, default=21)
    carried_over_days: Mapped[int] = mapped_column(Integer, default=0)
    responsibilities_json: Mapped[str] = mapped_column(Text, default="[]")
    avatar_hue: Mapped[int] = mapped_column(Integer, default=200)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime)

    department: Mapped[Department] = relationship(foreign_keys=[department_id])
    manager: Mapped["Employee | None"] = relationship(remote_side="Employee.id", foreign_keys=[manager_id])

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    @property
    def responsibilities(self) -> list[str]:
        try:
            return list(json.loads(self.responsibilities_json or "[]"))
        except ValueError:
            return []


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(120), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20))  # admin|manager|employee
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login: Mapped[datetime | None] = mapped_column(DateTime)

    employee: Mapped[Employee | None] = relationship()


class LeaveRequest(Base):
    __tablename__ = "leave_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    leave_type: Mapped[str] = mapped_column(String(20))  # annual|sick|unpaid|family|parental
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    working_days: Mapped[int] = mapped_column(Integer)
    comment: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|approved|rejected|cancelled
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime)
    decision_comment: Mapped[str | None] = mapped_column(Text)
    analysis_json: Mapped[str | None] = mapped_column(Text)
    ai_explanation: Mapped[str | None] = mapped_column(Text)
    ai_mode: Mapped[str | None] = mapped_column(String(10))

    employee: Mapped[Employee] = relationship()
    decided_by: Mapped[User | None] = relationship()

    @property
    def analysis(self) -> dict | None:
        return json.loads(self.analysis_json) if self.analysis_json else None


class Process(Base):
    """An onboarding or offboarding case for one employee."""

    __tablename__ = "processes"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(12))  # onboarding|offboarding
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    status: Mapped[str] = mapped_column(String(24))  # pending_approval|in_progress|awaiting_confirmation|completed|cancelled
    key_date: Mapped[date] = mapped_column(Date)  # first working day / last working day
    reason: Mapped[str | None] = mapped_column(String(30))
    notes: Mapped[str | None] = mapped_column(Text)
    buddy_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"), nullable=True)
    handover_to_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"), nullable=True)
    ai_plan: Mapped[str | None] = mapped_column(Text)
    welcome_email: Mapped[str | None] = mapped_column(Text)
    exit_questions_json: Mapped[str | None] = mapped_column(Text)
    # Language-neutral facts behind demo (template) texts, so they can be shown in any interface language.
    ai_facts_json: Mapped[str | None] = mapped_column(Text)
    ai_mode: Mapped[str | None] = mapped_column(String(10))
    unused_leave_days: Mapped[int | None] = mapped_column(Integer)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    approved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime)
    completed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)

    employee: Mapped[Employee] = relationship(foreign_keys=[employee_id])
    buddy: Mapped[Employee | None] = relationship(foreign_keys=[buddy_id])
    handover_to: Mapped[Employee | None] = relationship(foreign_keys=[handover_to_id])
    tasks: Mapped[list["Task"]] = relationship(back_populates="process", order_by="Task.sort_order", cascade="all, delete-orphan")
    documents: Mapped[list["Document"]] = relationship(back_populates="process", order_by="Document.id", cascade="all, delete-orphan")

    @property
    def exit_questions(self) -> list[str]:
        return json.loads(self.exit_questions_json) if self.exit_questions_json else []


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    process_id: Mapped[int] = mapped_column(ForeignKey("processes.id"))
    phase: Mapped[str] = mapped_column(String(20))
    title_ro: Mapped[str] = mapped_column(String(200))
    title_en: Mapped[str] = mapped_column(String(200))
    title_ru: Mapped[str] = mapped_column(String(200), default="")
    detail: Mapped[str | None] = mapped_column(String(300))
    executor: Mapped[str] = mapped_column(String(10))  # auto|ai|human
    assignee_type: Mapped[str] = mapped_column(String(12))  # system|hr|it|manager|employee|buddy|finance
    assignee_employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="todo")  # todo|done
    due_date: Mapped[date | None] = mapped_column(Date)
    link_type: Mapped[str | None] = mapped_column(String(12))  # equipment|access|document
    link_id: Mapped[int | None] = mapped_column(Integer)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    completed_by: Mapped[str | None] = mapped_column(String(120))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    process: Mapped[Process] = relationship(back_populates="tasks")
    assignee: Mapped[Employee | None] = relationship()


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    process_id: Mapped[int] = mapped_column(ForeignKey("processes.id"))
    kind: Mapped[str] = mapped_column(String(10))  # required|draft
    code: Mapped[str] = mapped_column(String(40))
    title_ro: Mapped[str] = mapped_column(String(160))
    title_en: Mapped[str] = mapped_column(String(160))
    title_ru: Mapped[str] = mapped_column(String(160), default="")
    status: Mapped[str] = mapped_column(String(12))  # pending|received|draft|approved
    content: Mapped[str | None] = mapped_column(Text)
    generated_by: Mapped[str | None] = mapped_column(String(12))  # template|ai_live|ai_demo
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    process: Mapped[Process] = relationship(back_populates="documents")


class Equipment(Base):
    __tablename__ = "equipment"

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    kind: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(100))
    serial: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(12))  # pending|assigned|returned
    assigned_at: Mapped[date | None] = mapped_column(Date)
    returned_at: Mapped[date | None] = mapped_column(Date)


class SystemAccess(Base):
    __tablename__ = "system_access"

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    system: Mapped[str] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(12))  # pending|active|revoked
    granted_at: Mapped[date | None] = mapped_column(Date)
    revoked_at: Mapped[date | None] = mapped_column(Date)


class Policy(Base):
    __tablename__ = "policies"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True)
    title_ro: Mapped[str] = mapped_column(String(120))
    title_en: Mapped[str] = mapped_column(String(120))
    title_ru: Mapped[str] = mapped_column(String(120), default="")
    content_ro: Mapped[str] = mapped_column(Text)
    content_en: Mapped[str] = mapped_column(Text)
    content_ru: Mapped[str] = mapped_column(Text, default="")
    keywords: Mapped[str] = mapped_column(String(300))


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    actor_name: Mapped[str] = mapped_column(String(120))
    actor_role: Mapped[str] = mapped_column(String(20))
    action: Mapped[str] = mapped_column(String(40), index=True)
    entity_type: Mapped[str | None] = mapped_column(String(20))
    entity_id: Mapped[int | None] = mapped_column(Integer)
    details_json: Mapped[str] = mapped_column(Text, default="{}")

    @property
    def details(self) -> dict:
        return json.loads(self.details_json or "{}")


class ActionProposal(Base):
    __tablename__ = "action_proposals"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    payload_json: Mapped[str] = mapped_column(Text)
    preview_json: Mapped[str] = mapped_column(Text)
    lang: Mapped[str] = mapped_column(String(2), default="ro")
    status: Mapped[str] = mapped_column(String(16), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    result_json: Mapped[str | None] = mapped_column(Text)


class AutomationPolicy(Base):
    __tablename__ = "automation_policies"
    manager_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    max_days: Mapped[int] = mapped_column(Integer, default=3)
    min_notice_days: Mapped[int] = mapped_column(Integer, default=10)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class IntegrationJob(Base):
    __tablename__ = "integration_jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    dedupe_key: Mapped[str] = mapped_column(String(180), unique=True)
    operation: Mapped[str] = mapped_column(String(40))
    payload_json: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    run_after: Mapped[datetime] = mapped_column(DateTime, default=now)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime)
    last_error: Mapped[str | None] = mapped_column(String(100))
    external_id: Mapped[str | None] = mapped_column(String(200))
    result_json: Mapped[str | None] = mapped_column(Text)
    process_id: Mapped[int | None] = mapped_column(ForeignKey("processes.id"))
    task_id: Mapped[int | None] = mapped_column(ForeignKey("tasks.id"))
    leave_id: Mapped[int | None] = mapped_column(ForeignKey("leave_requests.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class AutomationReceipt(Base):
    __tablename__ = "automation_receipts"
    key: Mapped[str] = mapped_column(String(180), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title_ro: Mapped[str] = mapped_column(String(160))
    title_en: Mapped[str] = mapped_column(String(160))
    title_ru: Mapped[str] = mapped_column(String(160), default="")
    body_ro: Mapped[str | None] = mapped_column(String(300))
    body_en: Mapped[str | None] = mapped_column(String(300))
    body_ru: Mapped[str | None] = mapped_column(String(300))
    link: Mapped[str | None] = mapped_column(String(120))
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class DocumentRevision(Base):
    __tablename__ = "document_revisions"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    content: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12))
    actor: Mapped[str] = mapped_column(String(120), default="Relevo")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    file_name: Mapped[str | None] = mapped_column(String(160))
    media_type: Mapped[str | None] = mapped_column(String(100))
    file_data: Mapped[bytes | None] = mapped_column(LargeBinary)
    document: Mapped[Document] = relationship()


class KnowledgeVersion(Base):
    __tablename__ = "knowledge_versions"
    __table_args__ = (UniqueConstraint("policy_key", "version", name="uq_knowledge_version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    policy_key: Mapped[str] = mapped_column(String(60), index=True)
    title: Mapped[str] = mapped_column(String(160))
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="draft")
    audience: Mapped[str] = mapped_column(String(12), default="all")
    text: Mapped[str] = mapped_column(Text)
    file_name: Mapped[str | None] = mapped_column(String(160))
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime)


Index("uq_knowledge_active", KnowledgeVersion.policy_key, unique=True,
      sqlite_where=KnowledgeVersion.status == "approved", postgresql_where=KnowledgeVersion.status == "approved")
