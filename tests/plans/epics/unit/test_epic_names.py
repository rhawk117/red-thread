"""What an epic's frontmatter names: the directory it is in, and its cases by alias and by id."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.errors import (
    CasePathError,
    MalformedAliasError,
    MismatchedIdError,
    UnknownCaseError,
    UnknownCasePathError,
    UnlistedCaseError,
)

from tests.casefile.ledger.builders import CASE_ID
from tests.params import as_params
from tests.plans.epics.builders import EPIC_ID
from tests.plans.epics.memory import STATE, EpicState, create_tickets, open_epic

if TYPE_CHECKING:
    from tests.plans.epics.memory import MemoryEpic

GONE = '20260101-gone'
COPIED_FROM = '20261126-another-goal'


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


def open_edited(*edits: tuple[str, str]) -> MemoryEpic:
    return open_epic(EpicState(tickets=create_tickets(), edits=edits))


class TestNamedEpic:
    @pytest.fixture
    def copied(self) -> MemoryEpic:
        return open_edited((f'id: {EPIC_ID}', f'id: {COPIED_FROM}'))

    def test_an_id_that_is_not_the_name_of_the_directory_is_refused(
        self, copied: MemoryEpic
    ) -> None:
        (issue,) = copied.find_problems()

        assert isinstance(issue, MismatchedIdError)
        assert (issue.record_id, issue.home) == (COPIED_FROM, EPIC_ID)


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
