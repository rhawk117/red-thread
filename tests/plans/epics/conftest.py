"""An accepted epic of two worktrees in memory: as written, published, and with its work merged."""

from datetime import timedelta
from typing import TYPE_CHECKING

import pytest

from tests.plans.epics.builders import STACK_BASES, STACK_ORDER, create_fields
from tests.plans.epics.memory import (
    EPIC_PATH,
    EpicState,
    create_ticket_plan,
    create_tickets,
    open_epic,
)
from tests.plans.issues.builders import MERGED_AT, create_pull

if TYPE_CHECKING:
    from tests.plans.epics.memory import MemoryEpic

RUNS_TO_SETTLE = 4


@pytest.fixture
def accepted_epic() -> MemoryEpic:
    tickets = {**create_tickets(), 'log-attempts': create_fields(after=('count-attempts',))}
    planned = {slug: fields.replace_with(plan=slug) for slug, fields in tickets.items()}
    return open_epic(EpicState(tickets=planned, plans=tuple(map(create_ticket_plan, planned))))


@pytest.fixture
def draft_epic(accepted_epic: MemoryEpic) -> MemoryEpic:
    accepted_epic.edit(EPIC_PATH, ('status: accepted', 'status: draft'))
    return accepted_epic


@pytest.fixture
def published_epic(accepted_epic: MemoryEpic) -> MemoryEpic:
    reports = [accepted_epic.publish() for _ in range(RUNS_TO_SETTLE)]
    assert reports[-1].steps == ()
    return accepted_epic


@pytest.fixture
def landed_epic(published_epic: MemoryEpic) -> MemoryEpic:
    published_epic.tracker.pulls.update({
        slug: (create_pull(base, number=number, merged_at=MERGED_AT - timedelta(hours=number)),)
        for number, (slug, base) in enumerate(zip(STACK_ORDER, STACK_BASES, strict=True), 10)
    })
    return published_epic
