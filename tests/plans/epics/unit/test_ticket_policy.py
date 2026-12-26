"""A ticket is sound when it owns real paths, rests on live findings and is linked both ways."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.epics.errors import (
    CrossWorktreeDependencyError,
    GroundlessTicketError,
    InvalidOwnedPathError,
    InvalidSlugError,
    MissingOwnsError,
    TicketShapeError,
    UnknownDependencyError,
    UnknownTicketPlanError,
    UnlinkedPlanError,
)
from red_thread_plans.errors import (
    RetiredFindingError,
    UnknownFindingError,
    WrongFindingKindError,
)

from tests.params import as_params
from tests.plans.document.builders import find_line_number
from tests.plans.epics.builders import create_fields
from tests.plans.epics.memory import (
    DOCS,
    EPIC_PATH,
    EpicState,
    create_ticket_plan,
    create_tickets,
    open_epic,
)

if TYPE_CHECKING:
    from red_thread_plans.errors import PlanError

OLD = 'old-docs'


@dataclass(slots=True, kw_only=True, frozen=True)
class FaultyTicket:
    name: str
    state: EpicState
    issue_type: type[PlanError]
    slug: str = DOCS
    marks: tuple[pytest.MarkDecorator, ...] = ()


def change_docs(**changes: object) -> EpicState:
    return EpicState(tickets=create_tickets(**changes))


def link_docs(epic: str | None) -> EpicState:
    plan = create_ticket_plan(DOCS).replace_with(epic=epic)
    return EpicState(tickets=create_tickets(plan=DOCS), plans=(plan,))


def ticket_shape_fault_cases() -> pytest.MarkDecorator:
    unknown_key = ('worktree: docs', 'worktree: docs\nowner: me')
    faults = (
        FaultyTicket(
            name='unreadable',
            state=EpicState(tickets=create_tickets(), edits=(unknown_key,)),
            issue_type=TicketShapeError,
        ),
        FaultyTicket(
            name='slug-with-a-capital',
            state=EpicState(tickets=create_tickets(), edits=((f'### {DOCS}', '### Docs'),)),
            slug='Docs',
            issue_type=InvalidSlugError,
        ),
        FaultyTicket(
            name='worktree-of-two-words',
            state=change_docs(worktree='the docs'),
            issue_type=InvalidSlugError,
        ),
        FaultyTicket(name='owns-nothing', state=change_docs(owns=()), issue_type=MissingOwnsError),
        FaultyTicket(
            name='owns-a-blank-path',
            state=change_docs(owns=('docs/', ' ')),
            issue_type=InvalidOwnedPathError,
        ),
        FaultyTicket(
            name='owns-an-absolute-path',
            state=change_docs(owns=('/etc/docs',)),
            issue_type=InvalidOwnedPathError,
        ),
        FaultyTicket(
            name='owns-a-path-that-climbs-out',
            state=change_docs(owns=('docs/../src/queue.py',)),
            issue_type=InvalidOwnedPathError,
        ),
        FaultyTicket(
            name='owns-the-root-as-a-dot',
            state=change_docs(owns=('.',)),
            issue_type=InvalidOwnedPathError,
        ),
        FaultyTicket(
            name='owns-two-paths-in-braces',
            state=change_docs(owns=('docs/{guide,design}.md',)),
            issue_type=InvalidOwnedPathError,
        ),
        FaultyTicket(
            name='owns-a-range-in-braces',
            state=change_docs(owns=('docs/part{1..3}.md',)),
            issue_type=InvalidOwnedPathError,
        ),
        FaultyTicket(
            name='owns-a-character-class',
            state=change_docs(owns=('docs/[ab].md',)),
            issue_type=InvalidOwnedPathError,
        ),
    )
    return pytest.mark.parametrize('fault', as_params(faults))


def ticket_link_fault_cases() -> pytest.MarkDecorator:
    dropped = create_fields(worktree='docs', dropped='not needed')
    faults = (
        FaultyTicket(
            name='plan-that-is-not-there',
            state=change_docs(plan='ghost'),
            issue_type=UnknownTicketPlanError,
        ),
        FaultyTicket(
            name='plan-of-another-epic',
            state=link_docs('20260101-another-epic'),
            issue_type=UnlinkedPlanError,
        ),
        FaultyTicket(
            name='plan-that-names-no-epic', state=link_docs(None), issue_type=UnlinkedPlanError
        ),
        FaultyTicket(
            name='after-a-ticket-that-is-not-there',
            state=change_docs(after=('ghost',)),
            issue_type=UnknownDependencyError,
        ),
        FaultyTicket(
            name='after-a-dropped-ticket',
            state=EpicState(tickets={OLD: dropped, **create_tickets(after=(OLD,))}),
            issue_type=UnknownDependencyError,
        ),
        FaultyTicket(
            name='after-a-ticket-in-another-worktree',
            state=change_docs(after=('cap-attempts',)),
            issue_type=CrossWorktreeDependencyError,
        ),
    )
    return pytest.mark.parametrize('fault', as_params(faults))


def ticket_ground_fault_cases() -> pytest.MarkDecorator:
    faults = (
        FaultyTicket(
            name='no-finding',
            state=change_docs(why='The owner wants it.'),
            issue_type=GroundlessTicketError,
        ),
        FaultyTicket(
            name='one-unknown-finding-of-two',
            state=change_docs(why='The owner wants it. (C1.e2, C1.e9)'),
            issue_type=UnknownFindingError,
        ),
        FaultyTicket(
            name='retired-finding',
            state=change_docs(why='The queue sleeps. (C1.e4)'),
            issue_type=RetiredFindingError,
        ),
        FaultyTicket(
            name='open-question',
            state=change_docs(why='The queue may sleep. (C1.e3)'),
            issue_type=WrongFindingKindError,
        ),
    )
    return pytest.mark.parametrize('fault', as_params(faults))


def ticket_promise_fault_cases() -> pytest.MarkDecorator:
    faults = (
        FaultyTicket(
            name='unknown-finding',
            state=change_docs(delivers='A capped job stops (C1.e9).'),
            issue_type=UnknownFindingError,
        ),
        FaultyTicket(
            name='retired-finding',
            state=change_docs(delivers='A capped job stops (C1.e4).'),
            issue_type=RetiredFindingError,
        ),
    )
    return pytest.mark.parametrize('fault', as_params(faults))


class TestTicketPolicy:
    def assert_named_alone_at_its_heading(self, fault: FaultyTicket) -> None:
        epic = open_epic(fault.state)
        line = find_line_number(epic.texts[EPIC_PATH], f'### {fault.slug}')
        problems = epic.find_problems()
        assert tuple(map(type, problems)) == (fault.issue_type,)
        assert str(problems[0]).startswith(f'line {line}: ')

    @ticket_shape_fault_cases()
    def test_a_ticket_that_is_written_wrong_is_named(self, fault: FaultyTicket) -> None:
        self.assert_named_alone_at_its_heading(fault)

    @ticket_link_fault_cases()
    def test_a_link_to_a_wrong_plan_or_ticket_is_named(self, fault: FaultyTicket) -> None:
        self.assert_named_alone_at_its_heading(fault)

    @ticket_ground_fault_cases()
    def test_a_why_without_live_grounds_is_named(self, fault: FaultyTicket) -> None:
        self.assert_named_alone_at_its_heading(fault)

    @ticket_promise_fault_cases()
    def test_a_promise_that_cites_no_live_finding_is_named(self, fault: FaultyTicket) -> None:
        self.assert_named_alone_at_its_heading(fault)
