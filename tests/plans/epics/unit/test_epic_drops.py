"""Dropped tickets: publish and close both end their issues, and the epic waits until they did."""

from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.epics.errors import UnclaimedPlanError
from red_thread_plans.issues.errors import SecretInIssueError

from tests.casefile.redaction.cases import LEAKED
from tests.params import as_params
from tests.plans.epics.builders import (
    BASE,
    EPIC_ID,
    STACK_ORDER,
    TITLE,
    create_fields,
    write_ticket,
)
from tests.plans.epics.memory import (
    DOCS,
    EPIC_PATH,
    FINISHED,
    create_ticket_plan,
    name_plan,
    settle,
)
from tests.plans.issues.builders import MERGED_AT, create_pull, name_issue

if TYPE_CHECKING:
    from pathlib import Path

    from red_thread_plans.domain import Frontmatter
    from red_thread_plans.issues.domain import Report

    from tests.plans.epics.memory import MemoryEpic

BOTTOM, CAPPED, *_ = STACK_ORDER
REPLANNED = 'cap-again'
EPIC_ISSUE = name_issue(1)
CAPPED_ISSUE = name_issue(3)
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


@dataclass(slots=True, kw_only=True, frozen=True)
class LeftPlan:
    name: str
    edits: tuple[tuple[str, str], ...] = ()
    advised: str
    unsaid: str
    marks: tuple[pytest.MarkDecorator, ...] = ()


def left_plan_cases() -> pytest.MarkDecorator:
    plans = (
        LeftPlan(name='published', advised='dropped', unsaid='epic: null'),
        LeftPlan(
            name='published-and-done', edits=(FINISHED,), advised='epic: null', unsaid='dropped'
        ),
        LeftPlan(
            name='never-published',
            edits=((f'issue: {CAPPED_ISSUE}', 'issue: null'),),
            advised='epic: null',
            unsaid='dropped',
        ),
    )
    return pytest.mark.parametrize('left', as_params(plans))


def kept_block_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'above',
        [
            pytest.param(CAPPED, id='above-the-ticket-planned-again'),
            pytest.param(DOCS, id='below-the-ticket-planned-again'),
        ],
    )


def plan_again(epic: MemoryEpic, plan: Frontmatter) -> None:
    epic.write_plan(plan)
    epic.edit(EPIC_PATH, (f'plan: {CAPPED}\n', f'plan: {plan.id}\n'))


def keep_as_dropped(epic: MemoryEpic, above: str) -> None:
    kept = write_ticket('old-cap', create_fields(plan=CAPPED, dropped='it is planned again'))
    heading = f'### {above}\n'
    epic.edit(EPIC_PATH, (heading, f'{kept}\n{heading}'))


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


class TestTicketPlannedAgain:
    @pytest.fixture
    def replanned_epic(self, published_epic: MemoryEpic) -> MemoryEpic:
        plan_again(published_epic, create_ticket_plan(REPLANNED))
        return published_epic

    @pytest.fixture
    def leaving_epic(self, replanned_epic: MemoryEpic, left: LeftPlan) -> MemoryEpic:
        replanned_epic.edit(name_plan(CAPPED), *left.edits)
        return replanned_epic

    @pytest.fixture
    def retired_epic(self, replanned_epic: MemoryEpic) -> MemoryEpic:
        keep_as_dropped(replanned_epic, DOCS)
        return replanned_epic

    @left_plan_cases()
    def test_only_a_plan_with_an_issue_and_work_to_do_is_to_be_dropped(
        self, leaving_epic: MemoryEpic, left: LeftPlan
    ) -> None:
        (problem,) = leaving_epic.find_problems()

        assert isinstance(problem, UnclaimedPlanError)
        assert problem.plan == CAPPED
        assert left.advised in str(problem)
        assert left.unsaid not in str(problem)

    def test_the_issue_of_a_plan_kept_as_dropped_is_closed_and_blocks_no_one(
        self, retired_epic: MemoryEpic
    ) -> None:
        settle(retired_epic)

        issues = retired_epic.tracker.issues
        assert issues.pop(CAPPED_ISSUE).is_closed
        assert all(CAPPED_ISSUE not in issue.blocked_by.urls for issue in issues.values())


class TestBranchUsedAgain:
    branch = 'retry-cap'
    planned_on = MERGED_AT.date() + timedelta(days=1)

    @pytest.fixture
    def reused_epic(self, published_epic: MemoryEpic, above: str) -> MemoryEpic:
        again = create_ticket_plan(REPLANNED)
        published_epic.edit(name_plan(CAPPED), ('branch: null', f'branch: {self.branch}'))
        published_epic.tracker.pulls[self.branch] = (create_pull(BASE),)
        plan_again(published_epic, again.replace_with(branch=self.branch, created=self.planned_on))
        keep_as_dropped(published_epic, above)
        settle(published_epic)
        return published_epic

    @kept_block_cases()
    def test_the_merged_work_of_the_old_plan_does_not_close_the_new_ticket(
        self, reused_epic: MemoryEpic
    ) -> None:
        report = reused_epic.publisher.close()

        (line,) = (line for line in report.waiting if line.startswith(f'ticket {CAPPED}:'))
        assert report.steps == ()
        assert 'before the plan was written' in line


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
