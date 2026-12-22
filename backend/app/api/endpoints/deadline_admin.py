"""Admin endpoints for deadlines: objects whose deadline is close or past, reminders about them,
and requests to move a deadline."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.security import require_admin
from backend.app.db.session import get_db
from backend.app.models.user import User
from backend.app.processes import engine
from backend.app.schemas.deadline import (
    DeadlineDecline,
    DeadlineReminderRequest,
    DeadlineReminderResponse,
    DeadlineRequestResponse,
    DueObjectResponse,
    PendingDeadlineRequestResponse,
)
from backend.app.schemas.error import RESPONSES_AUTH, RESPONSES_CRUD, RESPONSES_CRUD_CONFLICT, ErrorResponse
from backend.app.services import deadline_requests, reminders

router = APIRouter(prefix="/admin/deadlines", tags=["admin"])


@router.get("", response_model=list[DueObjectResponse], responses=RESPONSES_AUTH)
async def list_due_objects(admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    """Active objects whose deadline is close or past, the most overdue first."""
    return [
        DueObjectResponse(
            deal_id=due.deal.id,
            process_type=due.deal.process_type,
            client_name=due.deal.client_name,
            criticality=due.deal.criticality,
            stage_code=due.deal.current_stage.display_code if due.deal.current_stage else None,
            stage_name=due.deal.current_stage.name if due.deal.current_stage else None,
            due_date=due.state.due_date,
            days_left=due.state.days_left,
            level=due.state.level.value,
            author_id=due.deal.created_by_id,
            assignee_ids=[user.id for user in due.assignees],
            default_recipient_ids=[user.id for user in reminders.default_recipients(due)],
        )
        for due in await reminders.find_due_objects(db)
    ]


@router.post(
    "/{deal_id}/remind",
    response_model=DeadlineReminderResponse,
    responses={**RESPONSES_CRUD, 422: {"model": ErrorResponse, "description": "User not found or inactive"}},
)
async def remind_about_deadline(
    deal_id: int,
    data: DeadlineReminderRequest,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Send a reminder about an object's deadline to the chosen users."""
    try:
        sent = await reminders.send_manual_reminder(db, deal_id=deal_id, user_ids=data.user_ids, admin=admin)
    except reminders.DeadlineObjectNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Обʼєкт не знайдено або його термін ще не близько") from exc
    except reminders.ReminderTargetNotFound as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Працівника не знайдено або він неактивний") from exc
    return DeadlineReminderResponse(sent=sent)


@router.get("/requests", response_model=list[PendingDeadlineRequestResponse], responses=RESPONSES_AUTH)
async def list_deadline_requests(admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    """Open requests to move a deadline, oldest first."""
    return [
        PendingDeadlineRequestResponse(
            **deadline_requests.to_response(request).model_dump(),
            client_name=request.deal.client_name,
            process_type=request.deal.process_type,
        )
        for request in await deadline_requests.list_pending(db)
    ]


@router.post(
    "/requests/{request_id}/approve", response_model=DeadlineRequestResponse, responses=RESPONSES_CRUD_CONFLICT
)
async def approve_deadline_request(
    request_id: int, admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)
):
    """Approve a request: the object's deadline moves to the date asked."""
    return await _decide(db, request_id, admin, approve=True)


@router.post(
    "/requests/{request_id}/decline", response_model=DeadlineRequestResponse, responses=RESPONSES_CRUD_CONFLICT
)
async def decline_deadline_request(
    request_id: int,
    data: DeadlineDecline | None = None,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Decline a request, optionally saying why; its author is told either way."""
    return await _decide(db, request_id, admin, approve=False, reason=data.reason if data else None)


async def _decide(
    db: AsyncSession, request_id: int, admin: User, *, approve: bool, reason: str | None = None
) -> DeadlineRequestResponse:
    try:
        request = await deadline_requests.decide(db, request_id=request_id, admin=admin, approve=approve, reason=reason)
    except deadline_requests.RequestNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Запит не знайдено") from exc
    except deadline_requests.RequestAlreadyDecided as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "Запит уже розглянуто") from exc
    except engine.DealNotActive as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "Обʼєкт неактивний") from exc
    await db.refresh(request, ["deadline", "requested_by"])
    return deadline_requests.to_response(request)
