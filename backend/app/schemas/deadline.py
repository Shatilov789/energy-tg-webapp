"""Schemas for the admin's list of objects whose deadline is close or past, and reminders about them."""

from datetime import date

from pydantic import BaseModel, Field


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
