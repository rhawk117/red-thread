"""Finding ids in an epic: a short, misspelled or unknown one is refused wherever it stands."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_plans.errors import (
    MisspelledFindingIdError,
    ShorthandError,
    UnknownFindingError,
)

from tests.params import as_labelled_params, as_params
from tests.plans.document.builders import find_line_number
from tests.plans.epics.builders import INTENT, WHY, create_fields
from tests.plans.epics.memory import (
    DOCS,
    EPIC_PATH,
    EpicState,
    create_ticket_plan,
    create_tickets,
    open_epic,
)

if TYPE_CHECKING:
    from red_thread_plans.epics.domain import TicketFields
    from red_thread_plans.errors import PlanError

    from tests.plans.epics.memory import MemoryEpic

OLD = 'old-docs'
HEADING = f'### {OLD}'
CHANGES_HEADING = '## Changes\n'


@dataclass(slots=True, kw_only=True, frozen=True)
class FaultyId:
    name: str
    written: str
    issue_type: type[PlanError]
    marks: tuple[pytest.MarkDecorator, ...] = ()


@dataclass(slots=True, kw_only=True, frozen=True)
class ProsePlace:
    name: str
    edit: tuple[str, str]
    line: str
    marks: tuple[pytest.MarkDecorator, ...] = ()

    def fill(self, written: str) -> tuple[str, str]:
        old, new = self.edit
        return old, new.format(written)


def faulty_id_cases() -> pytest.MarkDecorator:
    faults = (
        FaultyId(name='range', written='C1.e1-e3', issue_type=ShorthandError),
        FaultyId(name='second-without-its-case', written='C1.e1, e3', issue_type=ShorthandError),
        FaultyId(name='leading-zero', written='C1.e03', issue_type=MisspelledFindingIdError),
        FaultyId(name='small-letter', written='c1.e1', issue_type=MisspelledFindingIdError),
        FaultyId(name='unknown', written='C1.e9', issue_type=UnknownFindingError),
    )
    return pytest.mark.parametrize('fault', as_params(faults))


def prose_place_cases() -> pytest.MarkDecorator:
    said = 'The owner keeps one pool ({}).'
    places = (
        ProsePlace(name='intent', edit=(INTENT, said), line=said),
        ProsePlace(
            name='non-goals',
            edit=('## Non-goals\n', f'## Non-goals\n\n- {said}\n'),
            line=f'- {said}',
        ),
        ProsePlace(
            name='changes',
            edit=(CHANGES_HEADING, f'{CHANGES_HEADING}\n- r2: {said}\n'),
            line=f'- r2: {said}',
        ),
    )
    return pytest.mark.parametrize('place', as_params(places))


def ticket_text_cases() -> pytest.MarkDecorator:
    fields = {
        'delivers': create_fields(delivers='The cap is described ({}).'),
        'why': create_fields(why='The owner set the cap. (C1.e2) It stands in {}.'),
        'why-of-a-dropped-ticket': create_fields(why='It was asked for ({}).', dropped='too late'),
        'reason-of-a-drop': create_fields(why='It was asked for.', dropped='too late ({})'),
    }
    return pytest.mark.parametrize('fields', as_labelled_params(fields))


def sound_id_cases() -> pytest.MarkDecorator:
    dropped = create_fields(why='It slept. (C1.e4)', dropped='C1.e5 replaced C1.e4.')
    states = {
        'retired-in-a-done-ticket-and-under-changes': EpicState(
            tickets=create_tickets(
                plan=DOCS, delivers='C1.e4 is described.', why='The sleep took a second. (C1.e4)'
            ),
            plans=(create_ticket_plan(DOCS, status='done'),),
            edits=((CHANGES_HEADING, f'{CHANGES_HEADING}\n- r2: C1.e5 replaced C1.e4.\n'),),
        ),
        'retired-in-a-dropped-ticket': EpicState(tickets={**create_tickets(), OLD: dropped}),
        'open-question-in-the-why-of-a-dropped-ticket': EpicState(
            tickets={
                **create_tickets(),
                OLD: create_fields(why='It was asked for. (C1.e3)', dropped='too late'),
            }
        ),
        'words-that-look-like-an-id': EpicState(
            tickets=create_tickets(delivers='The e2 pool is described.', why=f'{WHY} See E501.')
        ),
    }
    return pytest.mark.parametrize('state', as_labelled_params(states))


def fill_fields(fields: TicketFields, written: str) -> TicketFields:
    dropped = fields.dropped
    return fields.replace_with(
        delivers=fields.delivers.format(written),
        why=fields.why.format(written),
        dropped=None if dropped is None else dropped.format(written),
    )


def open_with_ticket(fields: TicketFields) -> MemoryEpic:
    return open_epic(EpicState(tickets={**create_tickets(), OLD: fields}))


class TestFindingIdsOfAnEpic:
    betweens = st.from_regex(r'[ ,;|()*:][abcdfgh ,;|()*:]{0,12} ', fullmatch=True)
    numbers = st.integers(min_value=1, max_value=99)
    reasons = st.sampled_from((None, 'too late'))

    @pytest.fixture
    def faulty(self, place: ProsePlace, fault: FaultyId) -> MemoryEpic:
        edits = (place.fill(fault.written),)
        return open_epic(EpicState(tickets=create_tickets(), edits=edits))

    @pytest.fixture
    def faulty_ticket(self, fields: TicketFields, fault: FaultyId) -> MemoryEpic:
        return open_with_ticket(fill_fields(fields, fault.written))

    def find_issue(self, epic: MemoryEpic, line: str) -> PlanError:
        (issue,) = epic.find_problems()
        assert str(issue).startswith(f'line {find_line_number(epic.texts[EPIC_PATH], line)}: ')
        return issue

    @faulty_id_cases()
    @prose_place_cases()
    def test_it_is_refused_in_every_section_with_its_line(
        self, faulty: MemoryEpic, place: ProsePlace, fault: FaultyId
    ) -> None:
        issue = self.find_issue(faulty, place.line.format(fault.written))

        assert type(issue) is fault.issue_type

    @faulty_id_cases()
    @ticket_text_cases()
    def test_it_is_refused_in_every_text_of_a_ticket_with_its_heading(
        self, faulty_ticket: MemoryEpic, fault: FaultyId
    ) -> None:
        issue = self.find_issue(faulty_ticket, HEADING)

        assert type(issue) is fault.issue_type

    @pytest.mark.regression
    @given(between=betweens, number=numbers, dropped=reasons)
    @example(between=' decision, ', number=3, dropped=None)
    @example(between=' decision, ', number=3, dropped='too late')
    def test_a_why_takes_no_id_without_its_case_whatever_stands_before_it(
        self, between: str, number: int, dropped: str | None
    ) -> None:
        fields = create_fields(
            why=f'The owner set the cap. (C1.e2{between}e{number})', dropped=dropped
        )

        issue = self.find_issue(open_with_ticket(fields), HEADING)

        assert isinstance(issue, ShorthandError)
        assert issue.written.endswith(f'e{number}')


class TestSoundIds:
    @sound_id_cases()
    def test_it_is_accepted_where_it_stands(self, state: EpicState) -> None:
        assert open_epic(state).find_problems() == ()
