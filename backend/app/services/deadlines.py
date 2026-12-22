"""Deadlines of objects: setting them and telling how close or past they are.

Dates are compared in the app's time zone (Settings.app_timezone), so "today" matches the calendar
people see.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import Enum
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import settings
from backend.app.models.audit import AuditAction
from backend.app.models.deadline import DealDeadline
from backend.app.models.deal import Deal
from backend.app.models.user import User
from backend.app.services.audit import log_action

# Audit log entries of deadline changes; the object log reads them back.
DEADLINE_ENTITY = "deal_deadline"


class DeadlineLevel(str, Enum):
    OK = "ok"
    SOON = "soon"  # within Settings.deadline_warning_days
    OVERDUE = "overdue"


@dataclass(frozen=True)
class DeadlineState:
    due_date: date
    # Negative once the deadline has passed: -3 means three days overdue.
    days_left: int

    @property
    def level(self) -> DeadlineLevel:
        if self.days_left < 0:
            return DeadlineLevel.OVERDUE
        if self.days_left <= settings.deadline_warning_days:
            return DeadlineLevel.SOON
        return DeadlineLevel.OK


def today(now: datetime | None = None) -> date:
    zone = ZoneInfo(settings.app_timezone)
    return (now.astimezone(zone) if now else datetime.now(zone)).date()


def deadline_state(deadline: DealDeadline, on: date) -> DeadlineState:
    return DeadlineState(due_date=deadline.due_date, days_left=(deadline.due_date - on).days)


async def set_object_deadline(db: AsyncSession, deal: Deal, due_date: date, actor: User) -> DealDeadline:
    """Set (or move) the deadline of the whole object; the change goes into the object log."""
    deadline = deal.object_deadline
    previous = deadline.due_date if deadline else None
    if previous == due_date:
        return deadline
    # Whole seconds: SQLite (tests) keeps notification times to the second, and a reminder sent
    # in the same second as the change must still count as sent after it.
    changed_at = datetime.now(UTC).replace(microsecond=0)
    if deadline is None:
        deadline = DealDeadline(deal_id=deal.id, due_date=due_date, set_by_id=actor.id, updated_at=changed_at)
        deal.deadlines.append(deadline)
    else:
        deadline.due_date = due_date
        deadline.set_by_id = actor.id
        deadline.updated_at = changed_at
    await db.flush()

    await log_action(
        db,
        user_id=actor.id,
        action=AuditAction.UPDATE,
        entity_type=DEADLINE_ENTITY,
        entity_id=deadline.id,
        deal_id=deal.id,
        details={"from": previous.isoformat() if previous else None, "to": due_date.isoformat()},
    )
    return deadline
