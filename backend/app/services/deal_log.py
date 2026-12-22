"""The object log: key events of a deal in time order — who did what and when.

Built from the deal, its stage visits and the audit log (who completed a stage, criticality and
deadline changes, deleted stage photos and documents).
Only completions are listed: a stage starts the moment the previous one is done, by the same
person, so the time between two completions is how long a stage took.
Stage chat messages and comments stay out: they live in the stage chat.
"""

import json
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.audit import AuditAction, AuditLog
from backend.app.models.deal import Deal, DealStageProgress, DealStatus, StageStatus
from backend.app.models.user import User
from backend.app.processes.definition import ProcessDefinition
from backend.app.processes.registry import PROCESSES
from backend.app.schemas.deal import DealLogEvent
from backend.app.services.deadline_requests import REQUEST_ENTITY
from backend.app.services.deadlines import DEADLINE_ENTITY
from backend.app.services.stage_documents import DOCUMENT_ENTITY
from backend.app.services.stage_photos import PHOTO_ENTITY

# Events at the same moment read in this order.
_RANK = {
    "created": 0,
    "criticality": 1,
    "deadline_request": 1,
    "deadline_request_decided": 1,
    "deadline": 1,
    "stage_done": 2,
    "photo_deleted": 2,
    "document_deleted": 2,
    "completed": 3,
    "closed": 3,
}


async def build_deal_log(db: AsyncSession, deal: Deal) -> list[DealLogEvent]:
    """Events of a deal loaded by engine.load_deal (with progress and stages), oldest first."""
    process = PROCESSES.get(deal.process_type)
    completed_by = await _completed_by(db, deal.id)
    criticality_changes = await _criticality_changes(db, deal.id)
    deadline_changes = await _audit_entries(db, deal.id, DEADLINE_ENTITY)
    request_entries = await _audit_entries(db, deal.id, REQUEST_ENTITY)
    photo_deletions = await _audit_entries(db, deal.id, PHOTO_ENTITY)
    document_deletions = await _audit_entries(db, deal.id, DOCUMENT_ENTITY)
    names = await _user_names(
        db,
        {
            deal.created_by_id,
            *completed_by.values(),
            *(
                entry.user_id
                for entry in [
                    *criticality_changes,
                    *deadline_changes,
                    *request_entries,
                    *photo_deletions,
                    *document_deletions,
                ]
            ),
        },
    )
    visits = {visit.id: visit for visit in deal.progress}

    events = [DealLogEvent(kind="created", at=_aware(deal.created_at), user_name=names.get(deal.created_by_id))]
    for visit in deal.progress:
        if _is_terminal(process, visit):
            # The end of a branch, not work to do: only the deal's own end goes into the log (below).
            continue
        if visit.status == StageStatus.DONE and visit.completed_at:
            events.append(_done_event(visit, names.get(completed_by.get(visit.id))))

    # Audit-based lines in the order they were written: same-moment lines keep their real order.
    audit_lines = [
        *((entry, _criticality_event) for entry in criticality_changes),
        *((entry, _request_event) for entry in request_entries),
        *((entry, _deadline_event) for entry in deadline_changes),
    ]
    for entry, make in sorted(audit_lines, key=lambda line: line[0].id):
        events.append(make(entry, names.get(entry.user_id)))
    for kind, entries in (("photo_deleted", photo_deletions), ("document_deleted", document_deletions)):
        for entry in entries:
            events.append(_file_deleted_event(kind, entry, names.get(entry.user_id), visits))

    end = _end_event(deal, process)
    if end:
        events.append(end)

    order = {id(event): index for index, event in enumerate(events)}
    return sorted(events, key=lambda e: (e.at, _RANK[e.kind], order[id(e)]))


def _done_event(visit: DealStageProgress, completed_by_name: str | None) -> DealLogEvent:
    stage = visit.stage
    decision_label = None
    if visit.decision is not None:
        decision_label = (stage.yes_label or "Так") if visit.decision else (stage.no_label or "Ні")
    return DealLogEvent(
        kind="stage_done",
        at=_aware(visit.completed_at),
        user_name=completed_by_name,
        progress_id=visit.id,
        stage_code=stage.display_code,
        stage_name=stage.name,
        decision_label=decision_label,
    )


def _file_deleted_event(
    kind: str, entry: AuditLog, user_name: str | None, visits: dict[int, DealStageProgress]
) -> DealLogEvent:
    """A stage photo or document deleted (stage_photos / stage_documents write it); the line opens that stage."""
    details = json.loads(entry.details or "{}")
    visit = visits.get(details.get("progress_id"))
    return DealLogEvent(
        kind=kind,
        at=_aware(entry.created_at),
        user_name=user_name,
        progress_id=visit.id if visit else None,
        stage_code=visit.stage.display_code if visit else None,
        stage_name=visit.stage.name if visit else None,
    )


def _criticality_event(entry: AuditLog, user_name: str | None) -> DealLogEvent:
    change = json.loads(entry.details or "{}")
    return DealLogEvent(
        kind="criticality",
        at=_aware(entry.created_at),
        user_name=user_name,
        criticality_from=change.get("from"),
        criticality_to=change.get("to"),
    )


def _deadline_event(entry: AuditLog, user_name: str | None) -> DealLogEvent:
    change = json.loads(entry.details or "{}")
    return DealLogEvent(
        kind="deadline",
        at=_aware(entry.created_at),
        user_name=user_name,
        deadline_from=date.fromisoformat(change["from"]) if change.get("from") else None,
        deadline_to=date.fromisoformat(change["to"]) if change.get("to") else None,
    )


def _request_event(entry: AuditLog, user_name: str | None) -> DealLogEvent:
    """A request to move the deadline (CREATE) or the admin's decision on it (UPDATE)."""
    details = json.loads(entry.details or "{}")
    asked = date.fromisoformat(details["to"]) if details.get("to") else None
    if entry.action == AuditAction.CREATE:
        return DealLogEvent(
            kind="deadline_request",
            at=_aware(entry.created_at),
            user_name=user_name,
            deadline_to=asked,
            reason=details.get("reason"),
        )
    return DealLogEvent(
        kind="deadline_request_decided",
        at=_aware(entry.created_at),
        user_name=user_name,
        deadline_to=asked,
        approved=bool(details.get("approved")),
        reason=details.get("reason"),
    )


def _end_event(deal: Deal, process: ProcessDefinition | None) -> DealLogEvent | None:
    """«Обʼєкт завершено / закрито» at the moment the deal reached its last terminal stage."""
    if deal.status == DealStatus.ACTIVE or not process:
        return None
    terminals = [p for p in deal.progress if _is_terminal(process, p) and p.completed_at]
    if not terminals:
        return None
    last = max(terminals, key=lambda p: (_aware(p.completed_at), p.id))
    kind = "completed" if deal.status == DealStatus.COMPLETED else "closed"
    return DealLogEvent(kind=kind, at=_aware(last.completed_at), stage_name=last.stage.name)


def _is_terminal(process: ProcessDefinition | None, visit: DealStageProgress) -> bool:
    """A stage that ends a branch; a stage since removed from the process code counts as work."""
    transition = process.transitions.get(visit.stage.stage_key, {}) if process else {}
    return bool(transition.get("terminal"))


async def _completed_by(db: AsyncSession, deal_id: int) -> dict[int, int]:
    """progress id → id of the user who completed that stage (engine.advance_deal writes it)."""
    rows = await db.execute(
        select(AuditLog.entity_id, AuditLog.user_id).where(
            AuditLog.deal_id == deal_id,
            AuditLog.entity_type == "deal_stage_progress",
            AuditLog.action == AuditAction.UPDATE,
        )
    )
    return {progress_id: user_id for progress_id, user_id in rows if progress_id and user_id}


async def _criticality_changes(db: AsyncSession, deal_id: int) -> list[AuditLog]:
    """Criticality changes of a deal (engine.set_criticality writes them), oldest first."""
    rows = await db.execute(
        select(AuditLog)
        .where(AuditLog.deal_id == deal_id, AuditLog.action == AuditAction.CRITICALITY_CHANGE)
        .order_by(AuditLog.created_at, AuditLog.id)
    )
    return list(rows.scalars())


async def _audit_entries(db: AsyncSession, deal_id: int, entity_type: str) -> list[AuditLog]:
    """Audit entries of one kind about a deal, oldest first."""
    rows = await db.execute(
        select(AuditLog)
        .where(AuditLog.deal_id == deal_id, AuditLog.entity_type == entity_type)
        .order_by(AuditLog.created_at, AuditLog.id)
    )
    return list(rows.scalars())


async def _user_names(db: AsyncSession, user_ids: set[int | None]) -> dict[int, str]:
    ids = {i for i in user_ids if i}
    if not ids:
        return {}
    users = (await db.execute(select(User).where(User.id.in_(ids)))).scalars()
    return {u.id: " ".join(filter(None, [u.first_name, u.last_name])) for u in users}


def _aware(moment: datetime) -> datetime:
    """SQLite gives back naive datetimes; treat them as UTC so all events compare."""
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)
