"""Reminders about object deadlines: who gets them, when, and how often.

When to remind is a list of rules (REMINDER_RULES): change or add one there. Each rule picks the
deadline level it applies to, its notification type, and whether it repeats. Moving a deadline
starts the rules over for that object.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.models.deadline import DealDeadline
from backend.app.models.deal import Deal, DealStageProgress, DealStatus, StageStatus
from backend.app.models.notification import Notification, NotificationType
from backend.app.models.user import User
from backend.app.services.deadlines import DeadlineLevel, DeadlineState, deadline_state, today
from backend.app.services.notifications import notify


@dataclass(frozen=True)
class ReminderRule:
    level: DeadlineLevel
    notification_type: NotificationType
    # None: once per deadline. Otherwise again after this long.
    repeat_after: timedelta | None
    title: Callable[[DeadlineState], str]


# The check runs every few hours; a repeat gap a little under a day keeps "once a day" daily.
DAILY = timedelta(hours=20)

REMINDER_RULES: tuple[ReminderRule, ...] = (
    ReminderRule(
        level=DeadlineLevel.SOON,
        notification_type=NotificationType.DEADLINE_SOON,
        repeat_after=None,
        title=lambda s: f"Термін спливає через {s.days_left} дн." if s.days_left else "Термін спливає сьогодні",
    ),
    ReminderRule(
        level=DeadlineLevel.OVERDUE,
        notification_type=NotificationType.DEADLINE_OVERDUE,
        repeat_after=DAILY,
        title=lambda s: f"Термін прострочено на {-s.days_left} дн.",
    ),
)


class ReminderTargetNotFound(Exception):
    """Some of the chosen users do not exist or are not active."""

    def __init__(self, user_ids: list[int]):
        super().__init__(f"Users not found or inactive: {user_ids}")
        self.user_ids = user_ids


class DeadlineObjectNotFound(Exception):
    """The object does not exist, is not active, or its deadline is not close or past."""


@dataclass(frozen=True)
class DueObject:
    """An active object whose deadline is close or past."""

    deal: Deal
    deadline: DealDeadline
    state: DeadlineState

    @property
    def visits_in_progress(self) -> list[DealStageProgress]:
        return [p for p in self.deal.progress if p.status == StageStatus.IN_PROGRESS]

    @property
    def assignees(self) -> list[User]:
        """Whoever has a stage of the object in progress (they did the stage before it)."""
        return [p.assigned_user for p in self.visits_in_progress if p.assigned_user]


async def find_due_objects(db: AsyncSession, on: date | None = None) -> list[DueObject]:
    """Active objects whose deadline is close or past, the most overdue first."""
    on = on or today()
    result = await db.execute(
        select(DealDeadline)
        .join(Deal, Deal.id == DealDeadline.deal_id)
        .where(Deal.status == DealStatus.ACTIVE, DealDeadline.progress_id.is_(None))
        .options(
            selectinload(DealDeadline.deal).selectinload(Deal.creator),
            selectinload(DealDeadline.deal).selectinload(Deal.current_stage),
            selectinload(DealDeadline.deal)
            .selectinload(Deal.progress)
            .options(selectinload(DealStageProgress.stage), selectinload(DealStageProgress.assigned_user)),
        )
    )
    due = []
    for deadline in result.scalars():
        state = deadline_state(deadline, on)
        if state.level != DeadlineLevel.OK:
            due.append(DueObject(deal=deadline.deal, deadline=deadline, state=state))
    return sorted(due, key=lambda d: d.state.days_left)


def default_recipients(due: DueObject) -> list[User]:
    """The object's author and whoever has a stage in progress, each once, active only."""
    recipients: dict[int, User] = {}
    for user in [due.deal.creator, *due.assignees]:
        if user is not None and user.is_active and not user.is_deleted:
            recipients.setdefault(user.id, user)
    return list(recipients.values())


async def send_auto_reminders(db: AsyncSession, now: datetime | None = None) -> int:
    """Apply the reminder rules to every due object. Returns how many reminders were sent."""
    now = now or datetime.now(UTC)
    due_objects = await find_due_objects(db, today(now))
    sent_before = await _sent_reminders(db, [d.deal.id for d in due_objects])

    sent = 0
    for due in due_objects:
        rule = next((r for r in REMINDER_RULES if r.level == due.state.level), None)
        if rule is None:
            continue
        for user in default_recipients(due):
            last = _last_sent(sent_before, due, rule, user)
            if last is not None and (rule.repeat_after is None or now - last < rule.repeat_after):
                continue
            await _remind(db, due, user, rule.notification_type, rule.title(due.state))
            sent += 1
    return sent


async def send_manual_reminder(db: AsyncSession, *, deal_id: int, user_ids: list[int], admin: User) -> int:
    """The admin reminds the chosen users about an object's deadline. Returns how many were sent."""
    due = next((d for d in await find_due_objects(db) if d.deal.id == deal_id), None)
    if due is None:
        raise DeadlineObjectNotFound(deal_id)

    users = await _active_users(db, user_ids)
    notification_type = (
        NotificationType.DEADLINE_OVERDUE
        if due.state.level == DeadlineLevel.OVERDUE
        else NotificationType.DEADLINE_SOON
    )
    for user in users:
        await _remind(db, due, user, notification_type, f"{_full_name(admin)} нагадує про термін")
    return len(users)


def describe(state: DeadlineState) -> str:
    """«до 03.03.2027 · лишилось 5 дн.» / «до 03.03.2027 · прострочено на 2 дн.»"""
    when = f"до {state.due_date.strftime('%d.%m.%Y')}"
    if state.days_left < 0:
        return f"{when} · прострочено на {-state.days_left} дн."
    if state.days_left == 0:
        return f"{when} · спливає сьогодні"
    return f"{when} · лишилось {state.days_left} дн."


async def _remind(
    db: AsyncSession, due: DueObject, user: User, notification_type: NotificationType, title: str
) -> None:
    deal = due.deal
    visits = due.visits_in_progress
    where = f"Обʼєкт №{deal.id} «{deal.client_name}»"
    if deal.current_stage:
        where += f" · Етап {deal.current_stage.display_code}: {deal.current_stage.name}"
    details = f"Термін {describe(due.state)}"
    await notify(
        db,
        user_id=user.id,
        notification_type=notification_type,
        title=title,
        message=f"{where}\n{details}",
        push_text=f"{title}\n{where}\n\n{details}",
        deal_id=deal.id,
        progress_id=visits[0].id if visits else None,
    )


async def _sent_reminders(db: AsyncSession, deal_ids: list[int]) -> list[tuple[int, int, NotificationType, datetime]]:
    """(user_id, deal_id, type, sent at) of every deadline reminder about these objects."""
    if not deal_ids:
        return []
    types = [rule.notification_type for rule in REMINDER_RULES]
    result = await db.execute(
        select(Notification.user_id, Notification.deal_id, Notification.type, Notification.created_at).where(
            Notification.deal_id.in_(deal_ids), Notification.type.in_(types)
        )
    )
    return [(user_id, deal_id, kind, _as_utc(created)) for user_id, deal_id, kind, created in result]


def _last_sent(sent: list, due: DueObject, rule: ReminderRule, user: User) -> datetime | None:
    """When this rule last reminded this user about this deadline, counting only since it was last set."""
    since = _as_utc(due.deadline.updated_at)
    times = [
        at
        for user_id, deal_id, kind, at in sent
        if user_id == user.id and deal_id == due.deal.id and kind == rule.notification_type and at >= since
    ]
    return max(times, default=None)


async def _active_users(db: AsyncSession, user_ids: list[int]) -> list[User]:
    unique_ids = set(user_ids)
    result = await db.execute(
        select(User).where(User.id.in_(unique_ids), User.is_active.is_(True), User.is_deleted.is_(False))
    )
    users = list(result.scalars().all())
    if len(users) != len(unique_ids):
        raise ReminderTargetNotFound(sorted(unique_ids - {u.id for u in users}))
    return sorted(users, key=lambda u: u.id)


def _as_utc(moment: datetime) -> datetime:
    """SQLite (tests) gives back naive timestamps; they are UTC."""
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _full_name(user: User) -> str:
    return " ".join(filter(None, [user.first_name, user.last_name]))
