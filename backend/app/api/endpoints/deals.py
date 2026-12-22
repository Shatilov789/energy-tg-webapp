"""Deal endpoints: HTTP layer over the workflow engine in backend.app.processes.engine."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.core.security import get_current_user, require_admin
from backend.app.db.session import get_db
from backend.app.models.deal import Deal, DealCriticality, DealStageProgress, DealStatus, Stage, StageStatus
from backend.app.models.user import User
from backend.app.processes import engine
from backend.app.processes.registry import PROCESSES
from backend.app.schemas.deadline import DeadlineRequestCreate
from backend.app.schemas.deal import (
    DealAdvance,
    DealCreate,
    DealCriticalityUpdate,
    DealDeadlineUpdate,
    DealDetailResponse,
    DealListItemResponse,
    DealLogEvent,
    DealStageProgressResponse,
    StageResponse,
)
from backend.app.schemas.error import RESPONSES_AUTH, RESPONSES_CRUD, RESPONSES_CRUD_CONFLICT
from backend.app.services import deadline_requests, deadlines
from backend.app.services.deal_log import build_deal_log

router = APIRouter(prefix="/deals", tags=["deals"])

# Sort key for the list: critical objects first.
_CRITICALITY_RANK = case(
    {DealCriticality.CRITICAL.value: 0, DealCriticality.HIGH.value: 1},
    value=Deal.criticality,
    else_=2,
)


def _to_http_error(exc: engine.WorkflowError) -> HTTPException:
    match exc:
        case engine.UnknownProcess():
            return HTTPException(status.HTTP_400_BAD_REQUEST, f"Невідомий процес: {exc}")
        case engine.CatalogNotSeeded():
            return HTTPException(status.HTTP_409_CONFLICT, "Довідник етапів не заповнено")
        case engine.DealNotFound():
            return HTTPException(status.HTTP_404_NOT_FOUND, "Обʼєкт не знайдено")
        case engine.DealNotActive():
            return HTTPException(status.HTTP_409_CONFLICT, "Обʼєкт неактивний")
        case engine.NoStageInProgress():
            return HTTPException(status.HTTP_409_CONFLICT, "Немає етапу в роботі")
        case engine.ProgressNotFound():
            return HTTPException(status.HTTP_404_NOT_FOUND, "Етап не знайдено або він неактивний")
        case engine.StageAlreadyCompleted():
            return HTTPException(status.HTTP_409_CONFLICT, "Цей етап уже пройдено")
        case engine.AmbiguousProgress():
            return HTTPException(
                status.HTTP_409_CONFLICT, f"Кілька етапів у роботі, вкажіть progress_id: {exc.progress_ids}"
            )
        case engine.StageDecisionRequired():
            return HTTPException(status.HTTP_409_CONFLICT, "Цей етап потребує рішення")
        case engine.StageNoLongerDefined():
            return HTTPException(status.HTTP_409_CONFLICT, "Цього етапу більше немає в процесі")
    raise exc


@router.get("/stages", response_model=list[StageResponse], responses=RESPONSES_AUTH)
async def list_stages(
    process_type: str = Query(default="СЕС"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List the Stage catalog for a process, in process order."""
    result = await db.execute(select(Stage).where(Stage.parent_process == process_type).order_by(Stage.order_index))
    return result.scalars().all()


@router.get("/", response_model=list[DealListItemResponse], responses=RESPONSES_AUTH)
async def list_deals(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all deals: critical first, then high, then normal; newest first within a level."""
    result = await db.execute(
        select(Deal)
        .options(selectinload(Deal.current_stage), selectinload(Deal.deadlines))
        .order_by(_CRITICALITY_RANK, Deal.created_at.desc(), Deal.id.desc())
    )
    return [_to_list_item(deal) for deal in result.scalars().all()]


@router.get("/{deal_id}", response_model=DealDetailResponse, responses=RESPONSES_CRUD)
async def get_deal(
    deal_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get one deal with its current stage and full progress history."""
    try:
        return _to_detail(await engine.load_deal(db, deal_id))
    except engine.WorkflowError as exc:
        raise _to_http_error(exc) from exc


@router.get("/{deal_id}/log", response_model=list[DealLogEvent], responses=RESPONSES_CRUD)
async def get_deal_log(
    deal_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """The object log: creation, stages done (who, decision), the end. Oldest first."""
    try:
        deal = await engine.load_deal(db, deal_id)
    except engine.WorkflowError as exc:
        raise _to_http_error(exc) from exc
    return await build_deal_log(db, deal)


@router.post("/", response_model=DealDetailResponse, status_code=status.HTTP_201_CREATED, responses=RESPONSES_AUTH)
async def create_deal(
    data: DealCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Register a new deal at the first stage of its process."""
    _check_due_date(data.due_date)
    try:
        deal = await engine.start_deal(
            db,
            actor=current_user,
            process_type=data.process_type,
            client_name=data.client_name,
            client_phone=data.client_phone,
            client_email=data.client_email,
            object_address=data.object_address,
            lead_source=data.lead_source,
            criticality=data.criticality,
            due_date=data.due_date,
        )
    except engine.WorkflowError as exc:
        raise _to_http_error(exc) from exc
    return _to_detail(deal)


@router.patch("/{deal_id}/deadline", response_model=DealDetailResponse, responses=RESPONSES_CRUD)
async def set_deal_deadline(
    deal_id: int,
    data: DealDeadlineUpdate,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Move an active object's deadline; only an admin can, the change goes into the log."""
    _check_due_date(data.due_date)
    try:
        deal = await engine.set_deadline(db, deal_id=deal_id, actor=admin, due_date=data.due_date)
    except engine.WorkflowError as exc:
        raise _to_http_error(exc) from exc
    return _to_detail(deal)


@router.post(
    "/{deal_id}/deadline-requests",
    response_model=DealDetailResponse,
    status_code=status.HTTP_201_CREATED,
    responses=RESPONSES_CRUD_CONFLICT,
)
async def request_deadline_change(
    deal_id: int,
    data: DeadlineRequestCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Ask the admins to move an active object's deadline; one open request per object."""
    _check_due_date(data.due_date)
    try:
        await deadline_requests.create_request(
            db, deal_id=deal_id, actor=current_user, due_date=data.due_date, reason=data.reason
        )
        deal = await engine.load_deal(db, deal_id)
    except engine.WorkflowError as exc:
        raise _to_http_error(exc) from exc
    except deadline_requests.NoDeadline as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "У обʼєкта немає терміну") from exc
    except deadline_requests.SameDate as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Це і є поточний термін") from exc
    except deadline_requests.RequestAlreadyPending as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "Запит на зміну терміну вже очікує рішення") from exc
    return _to_detail(deal)


def _check_due_date(due_date: date) -> None:
    if due_date < deadlines.today():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Термін не може бути в минулому")


@router.patch("/{deal_id}/criticality", response_model=DealDetailResponse, responses=RESPONSES_CRUD)
async def set_deal_criticality(
    deal_id: int,
    data: DealCriticalityUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Change how urgent an active object is; any active worker can, the change goes into the log."""
    try:
        deal = await engine.set_criticality(db, deal_id=deal_id, actor=current_user, criticality=data.criticality)
    except engine.WorkflowError as exc:
        raise _to_http_error(exc) from exc
    return _to_detail(deal)


@router.post("/{deal_id}/advance", response_model=DealDetailResponse, responses=RESPONSES_CRUD)
async def advance_deal(
    deal_id: int,
    data: DealAdvance,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Complete one in-progress stage and move the deal along its process graph."""
    try:
        deal = await engine.advance_deal(
            db,
            deal_id=deal_id,
            actor=current_user,
            decision=data.decision,
            comment=data.comment,
            progress_id=data.progress_id,
        )
    except engine.WorkflowError as exc:
        raise _to_http_error(exc) from exc
    return _to_detail(deal)


def _to_progress_response(progress: DealStageProgress) -> DealStageProgressResponse:
    return DealStageProgressResponse(
        id=progress.id,
        stage_id=progress.stage_id,
        stage_name=progress.stage.name,
        stage_code=progress.stage.display_code,
        role_owner=progress.stage.role_owner,
        is_decision=progress.stage.is_decision,
        yes_label=progress.stage.yes_label,
        no_label=progress.stage.no_label,
        status=progress.status.value,
        decision=progress.decision,
        started_at=progress.started_at,
        completed_at=progress.completed_at,
        comments=list(progress.comments),
    )


def _to_detail(deal: Deal) -> DealDetailResponse:
    # Rows entered in one transaction share created_at, so the id breaks the tie: branches keep a stable order.
    ordered = sorted(deal.progress, key=lambda p: (p.created_at, p.id))
    history = [_to_progress_response(p) for p in ordered]
    active = [_to_progress_response(p) for p in ordered if p.status == StageStatus.IN_PROGRESS]
    return DealDetailResponse(
        **_to_list_item(deal).model_dump(),
        current_stage_is_decision=active[0].is_decision if len(active) == 1 else False,
        pending_deadline_request=(
            deadline_requests.to_response(deal.pending_deadline_request) if deal.pending_deadline_request else None
        ),
        active_stages=active,
        history=history,
    )


def _to_list_item(deal: Deal) -> DealListItemResponse:
    return DealListItemResponse(
        id=deal.id,
        process_type=deal.process_type,
        client_name=deal.client_name,
        client_phone=deal.client_phone,
        client_email=deal.client_email,
        object_address=deal.object_address,
        lead_source=deal.lead_source,
        status=deal.status,
        closure_reason=deal.closure_reason,
        criticality=deal.criticality,
        due_date=deal.object_deadline.due_date if deal.object_deadline else None,
        created_at=deal.created_at,
        current_stage_name=deal.current_stage.name if deal.current_stage else None,
        current_stage_code=deal.current_stage.display_code if deal.current_stage else None,
        progress_percent=_progress_percent(deal),
    )


def _progress_percent(deal: Deal) -> int | None:
    """Position of the current stage among the process's stages, in display order.

    An estimate, not a count of visits: branches and loops mean a deal skips or repeats stages.
    """
    if deal.status == DealStatus.COMPLETED:
        return 100
    if deal.status != DealStatus.ACTIVE or not deal.current_stage:
        return None
    process = PROCESSES.get(deal.process_type)
    if not process or not process.stages:
        return None
    return min(100, round(deal.current_stage.order_index * 100 / len(process.stages)))
