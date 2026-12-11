"""Request bodies with validation. Error messages are codes; the frontend translates them."""

import re
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

NAME_RE = re.compile(r"^[A-Za-zÀ-ÿĂăÂâÎîȘșȚțŞşŢţ' -]{2,60}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
PHONE_RE = re.compile(r"^\+?[0-9 ]{9,16}$")


def valid_cnp(cnp: str) -> bool:
    """Romanian personal numeric code: 13 digits with a weighted checksum."""
    if not re.fullmatch(r"[1-9]\d{12}", cnp):
        return False
    weights = "279146358279"
    total = sum(int(cnp[i]) * int(weights[i]) for i in range(12))
    check = total % 11
    check = 1 if check == 10 else check
    return check == int(cnp[12])


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=1, max_length=200)


class DemoLoginIn(BaseModel):
    role: Literal["admin", "manager", "employee"]


LeaveType = Literal["annual", "sick", "unpaid", "family", "parental"]


class LeaveAnalyzeIn(BaseModel):
    leave_type: LeaveType
    start_date: date
    end_date: date


class LeaveCreateIn(LeaveAnalyzeIn):
    comment: str | None = Field(default=None, max_length=500)

    @field_validator("comment")
    @classmethod
    def strip_comment(cls, v: str | None) -> str | None:
        return v.strip() or None if v else None


class LeaveDecisionIn(BaseModel):
    decision: Literal["approve", "reject"]
    comment: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def reject_needs_reason(self):
        if self.decision == "reject" and len((self.comment or "").strip()) < 3:
            raise ValueError("leave.reject_reason_required")
        return self


class OnboardingIn(BaseModel):
    first_name: str
    last_name: str
    personal_email: str
    phone: str | None = None
    personal_id: str | None = None
    position: str = Field(min_length=2, max_length=100)
    department_id: int
    manager_id: int
    buddy_id: int | None = None
    start_date: date
    work_mode: Literal["office", "hybrid", "remote"] = "hybrid"
    contract_type: Literal["permanent", "fixed_term", "internship"] = "permanent"
    annual_leave_days: int = Field(default=21, ge=20, le=30)
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("first_name", "last_name")
    @classmethod
    def check_name(cls, v: str) -> str:
        v = v.strip()
        if not NAME_RE.match(v):
            raise ValueError("validation.name")
        return v

    @field_validator("personal_email")
    @classmethod
    def check_email(cls, v: str) -> str:
        v = v.strip().lower()
        if not EMAIL_RE.match(v) or len(v) > 120:
            raise ValueError("validation.email")
        return v

    @field_validator("phone")
    @classmethod
    def check_phone(cls, v: str | None) -> str | None:
        if not v or not v.strip():
            return None
        if not PHONE_RE.match(v.strip()):
            raise ValueError("validation.phone")
        return v.strip()

    @field_validator("personal_id")
    @classmethod
    def check_cnp(cls, v: str | None) -> str | None:
        if not v or not v.strip():
            return None
        if not valid_cnp(v.strip()):
            raise ValueError("validation.cnp")
        return v.strip()

    @field_validator("start_date")
    @classmethod
    def check_start(cls, v: date) -> date:
        today = date.today()
        if v < today - timedelta(days=7):
            raise ValueError("validation.start_past")
        if v > today + timedelta(days=366):
            raise ValueError("validation.start_far")
        return v

    @model_validator(mode="after")
    def buddy_not_manager(self):
        if self.buddy_id and self.buddy_id == self.manager_id:
            raise ValueError("validation.buddy_is_manager")
        return self


class OffboardingIn(BaseModel):
    employee_id: int
    last_day: date
    reason: Literal["resignation", "mutual", "contract_end", "dismissal", "retirement"]
    handover_to_id: int | None = None
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("last_day")
    @classmethod
    def check_last_day(cls, v: date) -> date:
        if v > date.today() + timedelta(days=180):
            raise ValueError("validation.last_day_far")
        return v


class TaskUpdateIn(BaseModel):
    done: bool


class DocumentUpdateIn(BaseModel):
    status: Literal["pending", "received", "draft", "approved"] | None = None
    content: str | None = Field(default=None, max_length=20000)


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=6000)


class ChatIn(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=30)

    @model_validator(mode="after")
    def last_is_user(self):
        if self.messages[-1].role != "user":
            raise ValueError("chat.last_must_be_user")
        if len(self.messages[-1].content) > 2000:
            raise ValueError("chat.too_long")
        return self
