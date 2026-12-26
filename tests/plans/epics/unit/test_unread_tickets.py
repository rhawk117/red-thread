"""Text under Tickets that cannot be read is named once, with nothing that only follows from it."""

from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_plans.epics.errors import StrayTicketTextError, TicketShapeError

from tests.casefile.findings.strategies import words
from tests.plans.document.builders import find_line_number
from tests.plans.epics.builders import create_fields, write_ticket
from tests.plans.epics.memory import (
    DOCS,
    EPIC_PATH,
    EpicState,
    create_ticket_plan,
    create_tickets,
    open_epic,
)
from tests.plans.epics.strategies import sound_fields

if TYPE_CHECKING:
    from red_thread_plans.epics.domain import TicketFields

    from tests.plans.epics.memory import MemoryEpic

TICKETS_HEADING = '## Tickets\n'


def break_ticket(slug: str) -> tuple[str, str]:
    block = f'### {slug}\n\n```yaml\n'
    return (block, f'{block}owner: me\n')


class TestUnreadTickets:
    picks = st.integers(min_value=0, max_value=20)
    claimed = EpicState(
        tickets=create_tickets(plan=DOCS),
        plans=(create_ticket_plan(DOCS),),
        edits=(break_ticket(DOCS),),
    )
    glued = EpicState(
        tickets={DOCS: create_fields(plan=DOCS), 'log': create_fields(after=(DOCS,))},
        plans=(create_ticket_plan(DOCS),),
        edits=((f'### {DOCS}', f'###{DOCS}'),),
    )

    def open_below(self, stray: str) -> MemoryEpic:
        edits = ((TICKETS_HEADING, f'{TICKETS_HEADING}\n{stray}'),)
        return open_epic(EpicState(tickets=create_tickets(), edits=edits))

    def assert_only_this_ticket_is_named(self, state: EpicState, slug: str) -> None:
        (problem,) = open_epic(state).find_problems()
        assert isinstance(problem, TicketShapeError), problem
        assert problem.ticket == slug

    @pytest.mark.regression
    @given(tickets=sound_fields, pick=picks)
    @example(tickets={'cap': create_fields(), 'log': create_fields(after=('cap',))}, pick=0)
    def test_a_ticket_after_one_that_cannot_be_read_is_not_named(
        self, tickets: dict[str, TicketFields], pick: int
    ) -> None:
        slug = tuple(tickets)[pick % len(tickets)]

        self.assert_only_this_ticket_is_named(
            EpicState(tickets=tickets, edits=(break_ticket(slug),)), slug
        )

    def test_the_plan_of_a_ticket_that_cannot_be_read_is_not_called_unclaimed(self) -> None:
        self.assert_only_this_ticket_is_named(self.claimed, DOCS)

    def test_text_above_the_first_ticket_hides_whatever_only_it_could_answer(self) -> None:
        (problem,) = open_epic(self.glued).find_problems()

        assert isinstance(problem, StrayTicketTextError), problem

    @pytest.mark.regression
    @given(name=words)
    @example(name='cap')
    def test_a_ticket_whose_heading_lacks_its_space_is_named_by_its_line(self, name: str) -> None:
        epic = self.open_below(write_ticket(name, create_fields()).replace('### ', '###', 1))

        (problem,) = epic.find_problems()

        assert isinstance(problem, StrayTicketTextError), problem
        assert problem.line == find_line_number(epic.texts[EPIC_PATH], f'###{name}')
