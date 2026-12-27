"""Schemas of the roles the administrator manages."""

from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from backend.app.models.role import Permission


class RoleData(BaseModel):
    """What the administrator fills in, both for a new role and for a changed one."""

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    permissions: list[Permission] = Field(default_factory=list)
    all_processes: bool = False
    processes: list[str] = Field(default_factory=list)
    all_executors: bool = False
    executors: list[str] = Field(default_factory=list)


class RoleResponse(RoleData):
    id: int
    user_count: int


class RoleOptions(BaseModel):
    """The processes and stage executors a role can be given."""

    processes: list[str]
    executors: list[str]
