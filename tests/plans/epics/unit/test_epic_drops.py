"""Dropped tickets: publish and close both end their issues, and the epic waits until they did."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.issues.errors import SecretInIssueError

from tests.casefile.redaction.cases import LEAKED
from tests.params import as_params
from tests.plans.epics.builders import EPIC_ID, STACK_ORDER, TITLE
from tests.plans.epics.memory import DOCS, EPIC_PATH, name_plan
from tests.plans.issues.builders import name_issue

if TYPE_CHECKING:
    from pathlib import Path

    from red_thread_plans.issues.domain import Report

    from tests.plans.epics.memory import MemoryEpic

BOTTOM = STACK_ORDER[0]
EPIC_ISSUE = name_issue(1)
DOCS_ISSUE = name_issue(5)
UNPLANNED = ('--reason', 'not planned')


@dataclass(slots=True, kw_only=True, frozen=True)
class LeakPlace:
    name: str
    path: Path
    edit: tuple[str, str]
    label: str
    marks: tuple[pytest.MarkDecorator, ...] = ()


def epic_leak_place_cases() -> pytest.MarkDecorator:
    planned = f'plan: {DOCS}\ndropped: '
    places = (
        LeakPlace(
            name='reason-a-ticket-was-dropped',
            path=EPIC_PATH,
            edit=(f'{planned}null', f'{planned}the key {LEAKED} leaked'),
            label=f'the reason ticket {DOCS} was dropped',
        ),
        LeakPlace(
            name='title-of-the-epic',
            path=EPIC_PATH,
            edit=(f'title: {TITLE}', f'title: Retire {LEAKED}'),
            label=f'the title of epic {EPIC_ID}',
        ),
        LeakPlace(
            name='title-of-a-ticket',
            path=name_plan(BOTTOM),
            edit=(f'title: Build {BOTTOM}', f'title: Retire {LEAKED}'),
            label=f'the title of ticket {BOTTOM}',
        ),
    )
    return pytest.mark.parametrize('place', as_params(places))


def list_closings(report: Report) -> list[tuple[str, tuple[str, ...]]]:
    closings = (step.command for step in report.steps if step.command[2] == 'close')
    return [(command[3], command[4:6]) for command in closings]


class TestOneTicketDropped:
    @pytest.fixture
    def dropped_epic(self, landed_epic: MemoryEpic) -> MemoryEpic:
        landed_epic.tracker.pulls.pop(DOCS)
        landed_epic.close()
        landed_epic.drop(DOCS, 'not needed')
        return landed_epic

    def test_close_ends_the_dropped_issue_first_and_the_epic_in_the_next_run(
        self, dropped_epic: MemoryEpic
    ) -> None:
        dropped, finished = dropped_epic.close(), dropped_epic.close()

        assert list_closings(dropped) == [(DOCS_ISSUE, UNPLANNED)]
        assert [line.split()[1] for line in dropped.waiting] == [EPIC_ID]
        assert not any(str(EPIC_PATH) in note for note in dropped.notes)
        assert list_closings(finished) == [(EPIC_ISSUE, ('--reason', 'completed'))]
        assert all(issue.is_closed for issue in dropped_epic.tracker.issues.values())


class TestEveryTicketDropped:
    @pytest.fixture
    def abandoned_epic(self, published_epic: MemoryEpic) -> MemoryEpic:
        for slug in STACK_ORDER:
            published_epic.drop(slug, 'not needed')
        return published_epic

    def test_publish_ends_every_issue_and_close_ends_the_epic_as_not_planned(
        self, abandoned_epic: MemoryEpic
    ) -> None:
        published, closed = abandoned_epic.publish(), abandoned_epic.close()

        assert sorted(list_closings(published)) == [
            (name_issue(number), UNPLANNED) for number in range(2, 6)
        ]
        assert list_closings(closed) == [(EPIC_ISSUE, UNPLANNED)]


class TestLeaks:
    @pytest.fixture
    def leaking_epic(self, published_epic: MemoryEpic, place: LeakPlace) -> MemoryEpic:
        published_epic.edit(place.path, place.edit)
        return published_epic

    @epic_leak_place_cases()
    def test_a_secret_beside_the_bodies_is_refused_and_not_repeated(
        self, leaking_epic: MemoryEpic, place: LeakPlace
    ) -> None:
        with pytest.raises(SecretInIssueError) as refused:
            leaking_epic.publisher.publish()

        assert refused.value.label == place.label
        assert LEAKED not in str(refused.value)
