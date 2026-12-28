"""A published epic under way: a worktree of three tickets, and one of docs, in memory."""

import pytest

from tests.plans.epics.memory import open_accepted_epic, settle
from tests.plans.progress.memory import MemoryProgress


@pytest.fixture
def under_way() -> MemoryProgress:
    epic = open_accepted_epic()
    settle(epic)
    return MemoryProgress(epic=epic)
