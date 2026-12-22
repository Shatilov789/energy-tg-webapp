"""Schemas for deadlines: the admin's list of objects whose deadline is close or past, reminders,
and requests to move a deadline."""

from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator


class DueObjectResponse(BaseModel):
    deal_id: int
    process_type: str
    client_name: str
    criticality: str
    stage_code: str | None
    stage_name: str | None
    due_date: date
    # Negative once the deadline has passed.
    days_left: int
    level: str  # "soon" | "overdue"
    author_id: int
    # Whoever has a stage in progress (they did the stage before it).
    assignee_ids: list[int]
    # Who the automatic reminder goes to; the admin's reminder dialog starts with them chosen.
    default_recipient_ids: list[int]


class DeadlineReminderRequest(BaseModel):
    user_ids: list[int] = Field(min_length=1)


class DeadlineReminderResponse(BaseModel):
    sent: int


class DeadlineRequestCreate(BaseModel):
    due_date: date
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def reason_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Вкажіть причину")
        return value


class DeadlineDecline(BaseModel):
    """Declining a request: the reason is optional."""

    reason: str | None = Field(default=None, max_length=500)

    @field_validator("reason")
    @classmethod
    def blank_is_none(cls, value: str | None) -> str | None:
        return (value or "").strip() or None


class DeadlineRequestResponse(BaseModel):
    """A request to move an object's deadline."""

    id: int
    deal_id: int
    current_due_date: date
    proposed_due_date: date
    reason: str
    status: str
    # Why an admin declined it, if they said.
    decision_reason: str | None = None
    requested_by_id: int
    requested_by_name: str
    created_at: datetime


class PendingDeadlineRequestResponse(DeadlineRequestResponse):
    """An open request in the admin's list: with the object it is about."""

    client_name: str
    process_type: str
