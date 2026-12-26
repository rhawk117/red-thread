"""What an epic's frontmatter names: the directory it is in, and its cases by alias and by id."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.epics.errors import UnknownTicketPlanError
from red_thread_plans.errors import (
    CasePathError,
    MalformedAliasError,
    MismatchedIdError,
    UnknownCaseError,
    UnknownCasePathError,
    UnlistedCaseError,
)

from tests.casefile.ledger.builders import CASE_ID
from tests.params import as_labelled_params, as_params
from tests.plans.epics.builders import EPIC_ID
from tests.plans.epics.memory import (
    DOCS,
    STATE,
    EpicState,
    create_ticket_plan,
    create_tickets,
    open_epic,
)

if TYPE_CHECKING:
    from tests.plans.epics.memory import MemoryEpic

GONE = '20260101-gone'
ANOTHER_EPIC = '20261126-another-goal'
WRONG_ID = (f'id: {EPIC_ID}', f'id: {ANOTHER_EPIC}')


@dataclass(slots=True, kw_only=True, frozen=True)
class LostCase:
    name: str
    case_id: str
    issue_type: type[object]
    advice: str
    marks: tuple[pytest.MarkDecorator, ...] = ()


def lost_case_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'lost',
        as_params((
            LostCase(
                name='unknown-id',
                case_id=GONE,
                issue_type=UnknownCaseError,
                advice=f'is not under {STATE}/: there is no {GONE}/case.md there',
            ),
            LostCase(
                name='path-to-a-case',
                case_id=f'{STATE}/{CASE_ID}/case.md',
                issue_type=CasePathError,
                advice=f'Give the id alone: {CASE_ID}.',
            ),
            LostCase(
                name='path-to-no-case',
                case_id=f'{STATE}/{GONE}/case.md',
                issue_type=UnknownCasePathError,
                advice=f'is a path that leads to no case in {STATE}/',
            ),
        )),
    )


def wrong_id_cases() -> pytest.MarkDecorator:
    planned = create_tickets(plan=DOCS)
    plan = create_ticket_plan(DOCS)
    borrowed = plan.replace_with(epic=ANOTHER_EPIC)
    states = {
        'tickets-without-plans': EpicState(tickets=create_tickets(), edits=(WRONG_ID,)),
        'plan-that-names-the-directory': EpicState(
            tickets=planned, plans=(plan,), edits=(WRONG_ID,)
        ),
        'plan-that-names-the-written-id': EpicState(
            tickets=planned, plans=(borrowed,), edits=(WRONG_ID,)
        ),
        'plan-of-the-written-id-that-no-ticket-names': EpicState(
            tickets=create_tickets(), plans=(borrowed,), edits=(WRONG_ID,)
        ),
    }
    return pytest.mark.parametrize('state', as_labelled_params(states))


def open_edited(*edits: tuple[str, str]) -> MemoryEpic:
    return open_epic(EpicState(tickets=create_tickets(), edits=edits))


class TestNamedEpic:
    @pytest.fixture
    def misnamed(self, state: EpicState) -> MemoryEpic:
        return open_epic(state)

    @pytest.fixture
    def losing_a_plan(self) -> MemoryEpic:
        return open_epic(EpicState(tickets=create_tickets(plan=GONE), edits=(WRONG_ID,)))

    @wrong_id_cases()
    def test_an_id_that_is_not_the_name_of_the_directory_is_the_one_thing_to_correct(
        self, misnamed: MemoryEpic
    ) -> None:
        (issue,) = misnamed.find_problems()

        assert isinstance(issue, MismatchedIdError)
        assert (issue.record_id, issue.home) == (ANOTHER_EPIC, EPIC_ID)

    def test_a_plan_that_is_not_there_is_named_beside_a_wrong_id(
        self, losing_a_plan: MemoryEpic
    ) -> None:
        issues = losing_a_plan.find_problems()

        assert {type(issue) for issue in issues} == {MismatchedIdError, UnknownTicketPlanError}


class TestNamedCases:
    @pytest.fixture
    def misnamed(self) -> MemoryEpic:
        return open_edited(('  C1: ', '  c1: '))

    @pytest.fixture
    def losing(self, lost: LostCase) -> MemoryEpic:
        return open_edited((f'  C1: {CASE_ID}', f'  C1: {lost.case_id}'))

    def test_a_case_under_another_key_than_its_alias_is_named_with_the_ids_it_leaves_out(
        self, misnamed: MemoryEpic
    ) -> None:
        issues = misnamed.find_problems()

        assert {type(issue) for issue in issues} == {MalformedAliasError, UnlistedCaseError}
        assert isinstance(issues[0], MalformedAliasError)
        assert f'"C1: {CASE_ID}"' in str(issues[0])

    @lost_case_cases()
    def test_a_missing_case_is_named_and_its_finding_ids_are_not_checked(
        self, losing: MemoryEpic, lost: LostCase
    ) -> None:
        (issue,) = losing.find_problems()

        assert type(issue) is lost.issue_type
        assert str(issue).startswith(f'case C1 ({lost.case_id}) ')
        assert lost.advice in str(issue)
