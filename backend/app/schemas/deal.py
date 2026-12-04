"""Deal / Stage schemas."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel

from backend.app.models.deal import DealCriticality, DealStatus
from backend.app.schemas.deadline import DeadlineRequestResponse


class StageResponse(BaseModel):
    id: int
    stage_key: str
    display_code: str
    name: str
    role_owner: str
    order_index: int
    is_decision: bool
    yes_label: str | None = None
    no_label: str | None = None

    model_config = {"from_attributes": True}


class DealCreate(BaseModel):
    process_type: str = "СЕС"
    client_name: str
    client_phone: str
    client_email: str | None = None
    object_address: str | None = None
    lead_source: str | None = None
    criticality: DealCriticality = DealCriticality.NORMAL
    # By when the object has to be done; required, not in the past (checked by the endpoint).
    due_date: date


class DealCriticalityUpdate(BaseModel):
    criticality: DealCriticality


class DealDeadlineUpdate(BaseModel):
    due_date: date


class DealResponse(BaseModel):
    id: int
    process_type: str
    client_name: str
    client_phone: str
    client_email: str | None
    object_address: str | None
    lead_source: str | None
    status: DealStatus
    closure_reason: str | None
    criticality: DealCriticality = DealCriticality.NORMAL
    # The deadline of the whole object; None for objects created before deadlines existed.
    due_date: date | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class DealListItemResponse(DealResponse):
    current_stage_name: str | None = None
    current_stage_code: str | None = None
    # How far the current stage sits in the process's display order, 0–100; None for a closed deal.
    progress_percent: int | None = None


class DealStageCommentResponse(BaseModel):
    id: int
    author_id: int | None
    comment_text: str
    is_system_event: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class DealStageProgressResponse(BaseModel):
    id: int
    stage_id: int
    stage_name: str
    stage_code: str
    role_owner: str | None = None
    is_decision: bool
    yes_label: str | None = None
    no_label: str | None = None
    status: str
    decision: bool | None
    started_at: datetime | None
    completed_at: datetime | None
    comments: list[DealStageCommentResponse] = []

    model_config = {"from_attributes": True}


class DealDetailResponse(DealListItemResponse):
    current_stage_is_decision: bool = False
    # The open request to move the deadline, shown in the object header.
    pending_deadline_request: DeadlineRequestResponse | None = None
    active_stages: list[DealStageProgressResponse] = []
    history: list[DealStageProgressResponse] = []


class DealAdvance(BaseModel):
    decision: bool | None = None
    comment: str | None = None
    progress_id: int | None = None


class DealLogEvent(BaseModel):
    """One line of the object log (GET /deals/{id}/log)."""

    kind: Literal[
        "created",
        "stage_done",
        "criticality",
        "deadline",
        "deadline_request",
        "deadline_request_decided",
        "photo_deleted",
        "document_deleted",
        "completed",
        "closed",
    ]
    at: datetime
    user_name: str | None = None
    progress_id: int | None = None
    stage_code: str | None = None
    stage_name: str | None = None
    decision_label: str | None = None
    # kind="criticality": the level before and after the change.
    criticality_from: DealCriticality | None = None
    criticality_to: DealCriticality | None = None
    # kind="deadline": the date before (None when first set) and after the change.
    deadline_from: date | None = None
    deadline_to: date | None = None
    # kind="deadline_request": the reason given (the date is deadline_to).
    # kind="deadline_request_decided": whether it was approved (the date asked is deadline_to)
    # and, for a decline, the admin's reason if they gave one.
    reason: str | None = None
    approved: bool | None = None
