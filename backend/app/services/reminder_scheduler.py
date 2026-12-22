"""Background check for deadline reminders: runs inside the API process, started and stopped by its lifespan."""

import asyncio
import contextlib
import logging

from backend.app.core.config import settings
from backend.app.db import session as session_module
from backend.app.services.reminders import send_auto_reminders

logger = logging.getLogger(__name__)

# The first check waits a little, so a restart does not race the start-up work.
FIRST_CHECK_DELAY_SECONDS = 60

_task: asyncio.Task | None = None


async def check_deadlines() -> int:
    """One check in its own transaction; pushes go out only after it commits."""
    async with session_module.async_session() as db:
        sent = await send_auto_reminders(db)
        await db.commit()
        await session_module.run_after_commit(db)
    if sent:
        logger.info("Deadlines: sent %d reminder(s)", sent)
    return sent


async def _run_forever() -> None:
    await asyncio.sleep(FIRST_CHECK_DELAY_SECONDS)
    while True:
        try:
            await check_deadlines()
        except Exception:
            logger.exception("Deadline check failed")
        await asyncio.sleep(settings.reminder_check_hours * 3600)


def start_reminders() -> None:
    global _task
    _task = asyncio.create_task(_run_forever(), name="deadline-reminders")


async def stop_reminders() -> None:
    global _task
    if _task is None:
        return
    _task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await _task
    _task = None
