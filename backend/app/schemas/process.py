"""Schemas of a business process as a graph."""

from typing import Literal

from pydantic import BaseModel


class ProcessStage(BaseModel):
    key: str
    code: str
    name: str
    role: str
    is_decision: bool
    # Reaching the stage ends the object: "closed" (called off) or "completed"; None for the others.
    ends: Literal["closed", "completed"] | None


class ProcessTransition(BaseModel):
    source: str
    target: str
    kind: Literal["next", "yes", "no", "parallel"]
    # Set on the two ways out of a decision that is not a plain yes/no question.
    label: str | None


class ProcessGraph(BaseModel):
    """Stages in their display order, the first one starts an object."""

    name: str
    stages: list[ProcessStage]
    transitions: list[ProcessTransition]
