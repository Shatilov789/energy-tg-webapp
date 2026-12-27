"""Every stage belongs to an executor from the single list."""

from backend.app.processes.executors import EXECUTORS
from backend.app.processes.registry import PROCESSES


def _owners() -> set[str]:
    return {role_owner for process in PROCESSES.values() for *_, role_owner, _is_decision in process.stages}


def test_every_stage_owner_is_a_known_executor():
    assert _owners() - set(EXECUTORS) == set()


def test_no_executor_is_left_without_stages():
    assert set(EXECUTORS) - _owners() == set()


def test_executor_names_are_not_repeated():
    assert len(EXECUTORS) == len(set(EXECUTORS))


def test_stage_names_spell_pm_like_the_executor():
    """The Cyrillic «РМ» looks the same on screen, but a search for «PM» does not find it."""
    cyrillic_pm = "\u0420\u041c"
    names = [name for process in PROCESSES.values() for _, _, name, _, _ in process.stages]
    assert [name for name in names if cyrillic_pm in name] == []
