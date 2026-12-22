"""Requests to move an object's deadline: a worker asks, every admin hears about it, one admin decides.

Approving moves the deadline (services.deadlines writes that log line); the request and the decision
get log lines of their own.
"""

from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.models.audit import AuditAction
from backend.app.models.deadline_request import DeadlineChangeRequest, DeadlineRequestStatus
from backend.app.models.deal import Deal, DealStatus
from backend.app.models.notification import NotificationType
from backend.app.models.user import User, UserRole
from backend.app.processes import engine
from backend.app.schemas.deadline import DeadlineRequestResponse
from backend.app.services.audit import log_action
from backend.app.services.deadlines import set_object_deadline
from backend.app.services.notifications import notify, resolve_action

# Audit log entries of requests and decisions; the object log reads them back.
REQUEST_ENTITY = "deadline_request"


class DeadlineRequestError(Exception):
    """A request that cannot be made or decided."""


class NoDeadline(DeadlineRequestError):
    pass


class SameDate(DeadlineRequestError):
    pass


class RequestAlreadyPending(DeadlineRequestError):
    pass


class RequestNotFound(DeadlineRequestError):
    pass


class RequestAlreadyDecided(DeadlineRequestError):
    pass


async def create_request(
    db: AsyncSession, *, deal_id: int, actor: User, due_date: date, reason: str
) -> DeadlineChangeRequest:
    """Ask to move an active object's deadline; every other active admin is notified."""
    deal = await engine.load_deal(db, deal_id, for_update=True)
    if deal.status != DealStatus.ACTIVE:
        raise engine.DealNotActive(deal_id)
    deadline = deal.object_deadline
    if deadline is None:
        raise NoDeadline(deal_id)
    if deadline.due_date == due_date:
        raise SameDate(deal_id)
    if deal.pending_deadline_request is not None:
        raise RequestAlreadyPending(deal_id)

    request = DeadlineChangeRequest(
        deal_id=deal.id,
        deadline_id=deadline.id,
        requested_by_id=actor.id,
        proposed_due_date=due_date,
        reason=reason,
        status=DeadlineRequestStatus.PENDING.value,
    )
    db.add(request)
    await db.flush()
    await log_action(
        db,
        user_id=actor.id,
        action=AuditAction.CREATE,
        entity_type=REQUEST_ENTITY,
        entity_id=request.id,
        deal_id=deal.id,
        details={"from": deadline.due_date.isoformat(), "to": due_date.isoformat(), "reason": reason},
    )

    title = f"{_full_name(actor)} просить перенести термін"
    text = f"{_where(deal)}\nдо {_fmt(deadline.due_date)} → до {_fmt(due_date)}\n{reason}"
    for admin in await _active_admins(db, exclude_id=actor.id):
        await notify(
            db,
            user_id=admin.id,
            notification_type=NotificationType.DEADLINE_REQUEST,
            title=title,
            message=text,
            push_text=f"{title}\n{text}",
            deal_id=deal.id,
        )
    return request


async def decide(
    db: AsyncSession, *, request_id: int, admin: User, approve: bool, reason: str | None = None
) -> DeadlineChangeRequest:
    """Approve (the deadline moves) or decline a pending request, a decline optionally with a reason.

    The request's author is notified either way, with the reason if one was given.
    """
    request = await db.get(DeadlineChangeRequest, request_id)
    if request is None:
        raise RequestNotFound(request_id)
    deal = await engine.load_deal(db, request.deal_id, for_update=True)
    await db.refresh(request)  # the row may have been decided while we waited for the lock
    if request.status != DeadlineRequestStatus.PENDING.value:
        raise RequestAlreadyDecided(request_id)
    if approve and deal.status != DealStatus.ACTIVE:
        raise engine.DealNotActive(deal.id)

    request.status = (DeadlineRequestStatus.APPROVED if approve else DeadlineRequestStatus.DECLINED).value
    request.decided_by_id = admin.id
    request.decided_at = datetime.now(UTC)
    request.decision_reason = None if approve else (reason or None)
    await db.flush()
    await log_action(
        db,
        user_id=admin.id,
        action=AuditAction.UPDATE,
        entity_type=REQUEST_ENTITY,
        entity_id=request.id,
        deal_id=deal.id,
        details={
            "approved": approve,
            "to": request.proposed_due_date.isoformat(),
            "reason": request.decision_reason,
        },
    )
    # Decided: the request leaves every admin's «Активні».
    await resolve_action(db, notification_type=NotificationType.DEADLINE_REQUEST, deal_id=deal.id)
    if approve:
        await set_object_deadline(db, deal, request.proposed_due_date, admin)

    requester = await db.get(User, request.requested_by_id)
    if requester and requester.is_active and requester.id != admin.id:
        if approve:
            title = "Запит на термін прийнято"
            text = f"{_where(deal)}\nНовий термін: до {_fmt(request.proposed_due_date)} · {_full_name(admin)}"
        else:
            title = "Запит на термін відхилено"
            text = f"{_where(deal)}\nЗапит: до {_fmt(request.proposed_due_date)} · {_full_name(admin)}"
            if request.decision_reason:
                text += f"\nПричина: {request.decision_reason}"
        await notify(
            db,
            user_id=requester.id,
            notification_type=NotificationType.DEADLINE_REQUEST_DECIDED,
            title=title,
            message=text,
            push_text=f"{title}\n{text}",
            deal_id=deal.id,
        )
    return request


async def list_pending(db: AsyncSession) -> list[DeadlineChangeRequest]:
    """Open requests on active objects, oldest first."""
    result = await db.execute(
        select(DeadlineChangeRequest)
        .join(Deal, Deal.id == DeadlineChangeRequest.deal_id)
        .where(
            DeadlineChangeRequest.status == DeadlineRequestStatus.PENDING.value,
            Deal.status == DealStatus.ACTIVE,
        )
        .options(
            selectinload(DeadlineChangeRequest.deal),
            selectinload(DeadlineChangeRequest.deadline),
            selectinload(DeadlineChangeRequest.requested_by),
        )
        .order_by(DeadlineChangeRequest.created_at, DeadlineChangeRequest.id)
    )
    return list(result.scalars().all())


async def _active_admins(db: AsyncSession, *, exclude_id: int) -> list[User]:
    result = await db.execute(
        select(User).where(
            User.role == UserRole.ADMIN,
            User.is_active.is_(True),
            User.is_deleted.is_(False),
            User.id != exclude_id,
        )
    )
    return list(result.scalars().all())


def _where(deal: Deal) -> str:
    return f"Обʼєкт №{deal.id} «{deal.client_name}»"


def _fmt(day: date) -> str:
    return day.strftime("%d.%m.%Y")


def _full_name(user: User) -> str:
    return " ".join(filter(None, [user.first_name, user.last_name]))


def to_response(request: DeadlineChangeRequest) -> DeadlineRequestResponse:
    """Needs request.deadline and request.requested_by loaded."""
    return DeadlineRequestResponse(
        id=request.id,
        deal_id=request.deal_id,
        current_due_date=request.deadline.due_date,
        proposed_due_date=request.proposed_due_date,
        reason=request.reason,
        status=request.status,
        decision_reason=request.decision_reason,
        requested_by_id=request.requested_by_id,
        requested_by_name=_full_name(request.requested_by),
        created_at=request.created_at,
    )
