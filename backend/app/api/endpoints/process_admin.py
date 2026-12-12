"""Admin view of the business processes. Read-only: they are defined in backend/app/processes."""

from fastapi import APIRouter, Depends, HTTPException, status

from backend.app.core.security import require_admin
from backend.app.models.user import User
from backend.app.processes.definition import ProcessDefinition
from backend.app.processes.registry import PROCESSES
from backend.app.schemas.error import RESPONSES_CRUD
from backend.app.schemas.process import ProcessGraph, ProcessStage, ProcessTransition

router = APIRouter(prefix="/admin/processes", tags=["admin"])


@router.get("/{name}", response_model=ProcessGraph, responses=RESPONSES_CRUD)
async def get_process_graph(name: str, admin: User = Depends(require_admin)):
    """The stages and transitions that the engine follows."""
    process = PROCESSES.get(name)
    if not process:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Процес не знайдено")
    return _to_graph(process)


def _to_graph(process: ProcessDefinition) -> ProcessGraph:
    return ProcessGraph(
        name=process.name,
        stages=[
            ProcessStage(
                key=key,
                code=code,
                name=name,
                role=role,
                is_decision=is_decision,
                ends=process.terminal_status(key),
            )
            for code, key, name, role, is_decision in process.stages
        ],
        transitions=[transition for stage in process.stages for transition in _ways_out(process, stage[1])],
    )


def _ways_out(process: ProcessDefinition, stage_key: str) -> list[ProcessTransition]:
    entry = process.transitions[stage_key]
    if "parallel" in entry:
        return [
            ProcessTransition(source=stage_key, target=target, kind="parallel", label=None)
            for target in entry["parallel"]
        ]
    yes_label, no_label = process.decision_labels.get(stage_key, (None, None))
    labels = {"yes": yes_label, "no": no_label}
    # A terminal stage has none of these.
    return [
        ProcessTransition(source=stage_key, target=entry[kind], kind=kind, label=labels.get(kind))
        for kind in ("next", "yes", "no")
        if kind in entry
    ]
