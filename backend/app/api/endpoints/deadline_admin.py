"""Admin endpoints for deadlines: objects whose deadline is close or past, and reminders about them."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.security import require_admin
from backend.app.db.session import get_db
from backend.app.models.user import User
from backend.app.schemas.deadline import DeadlineReminderRequest, DeadlineReminderResponse, DueObjectResponse
from backend.app.schemas.error import RESPONSES_AUTH, RESPONSES_CRUD, ErrorResponse
from backend.app.services import reminders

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
