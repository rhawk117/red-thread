"""An accepted epic of two worktrees in memory: as written, published, and with its work merged."""

from datetime import timedelta
from typing import TYPE_CHECKING

import pytest

from tests.plans.epics.builders import STACK_BASES, STACK_ORDER
from tests.plans.epics.memory import EPIC_PATH, open_accepted_epic, settle
from tests.plans.issues.builders import MERGED_AT, create_pull

if TYPE_CHECKING:
    from tests.plans.epics.memory import MemoryEpic


@pytest.fixture
def accepted_epic() -> MemoryEpic:
    return open_accepted_epic()


@pytest.fixture
def draft_epic(accepted_epic: MemoryEpic) -> MemoryEpic:
    accepted_epic.edit(EPIC_PATH, ('status: accepted', 'status: draft'))
    return accepted_epic


@pytest.fixture
def published_epic(accepted_epic: MemoryEpic) -> MemoryEpic:
    settle(accepted_epic)
    return accepted_epic


@pytest.fixture
def landed_epic(published_epic: MemoryEpic) -> MemoryEpic:
    published_epic.tracker.pulls.update({
        slug: (create_pull(base, number=number, merged_at=MERGED_AT - timedelta(hours=number)),)
        for number, (slug, base) in enumerate(zip(STACK_ORDER, STACK_BASES, strict=True), 10)
    })
    return published_epic
