"""What later findings and missing plans do to an epic whose tickets land one by one."""

from typing import TYPE_CHECKING

import pytest
from red_thread_plans.epics.errors import WorktreeCollisionError
from red_thread_plans.epics.policy import NO_PLAN
from red_thread_plans.errors import RetiredFindingError
from red_thread_plans.packaged import load_issue_wording

from tests.plans.epics.builders import create_fields
from tests.plans.epics.memory import (
    DOCS,
    EPIC_PATH,
    FINISHED,
    EpicState,
    create_ticket_plan,
    create_tickets,
    name_plan,
    open_epic,
    settle,
)
from tests.plans.issues.builders import create_tracked, name_issue

if TYPE_CHECKING:
    from red_thread_plans.domain import Status
    from red_thread_plans.issues.domain import Report

    from tests.plans.epics.memory import MemoryEpic

STACKED = ('count', 'cap', 'log')
RETIRED = 'C1.e4'
WHY = f'The owner set the cap when the sleep was found. ({RETIRED})'


def unlanded_status_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('status', ['draft', 'accepted'])


def landing_order_cases() -> pytest.MarkDecorator:
    orders = {
        'from-the-bottom': STACKED,
        'from-the-top': STACKED[::-1],
        'the-middle-first': ('cap', 'count', 'log'),
    }
    return pytest.mark.parametrize(
        'order', [pytest.param(order, id=name) for name, order in orders.items()]
    )


class TestRetiredGrounds:
    def open_with(self, status: Status) -> MemoryEpic:
        tickets = {
            DOCS: create_fields(plan=DOCS, why=WHY, delivers=f'It is told. ({RETIRED})'),
            'log': create_fields(after=(DOCS,)),
        }
        return open_epic(
            EpicState(tickets=tickets, plans=(create_ticket_plan(DOCS, status=status),))
        )

    @pytest.fixture
    def landed(self) -> MemoryEpic:
        return self.open_with('done')

    @unlanded_status_cases()
    def test_a_ticket_still_to_land_may_not_rest_on_a_finding_that_was_replaced(
        self, status: Status
    ) -> None:
        problems = self.open_with(status).find_problems()

        assert [type(problem) for problem in problems] == [RetiredFindingError] * 2

    def test_a_ticket_that_landed_keeps_the_finding_it_rested_on(self, landed: MemoryEpic) -> None:
        assert landed.find_problems() == ()

    def test_the_issue_of_the_epic_says_the_finding_was_replaced(self, landed: MemoryEpic) -> None:
        landed.publish()

        (body,) = (issue.body for issue in landed.tracker.issues.values())
        assert f'- {load_issue_wording().retired} [{RETIRED}]' in body


class TestPathsOfLandedWork:
    def open_with(self, status: Status) -> MemoryEpic:
        tickets = {
            DOCS: create_fields(worktree='docs', owns=('docs/',), plan=DOCS),
            'guide': create_fields(worktree='guide', owns=('docs/guide.md',)),
        }
        return open_epic(
            EpicState(tickets=tickets, plans=(create_ticket_plan(DOCS, status=status),))
        )

    @pytest.fixture
    def landed(self) -> MemoryEpic:
        return self.open_with('done')

    @pytest.fixture
    def unlanded(self, status: Status) -> MemoryEpic:
        return self.open_with(status)

    @unlanded_status_cases()
    def test_a_ticket_still_to_land_holds_its_paths(self, unlanded: MemoryEpic) -> None:
        problems = unlanded.find_problems()

        assert [type(problem) for problem in problems] == [WorktreeCollisionError]

    def test_a_ticket_that_landed_leaves_its_paths_to_another_worktree(
        self, landed: MemoryEpic
    ) -> None:
        assert landed.find_problems() == ()


class TestLandingInAnyOrder:
    @pytest.fixture
    def published(self) -> MemoryEpic:
        tickets = {slug: create_fields(plan=slug) for slug in STACKED}
        epic = open_epic(EpicState(tickets=tickets, plans=tuple(map(create_ticket_plan, STACKED))))
        settle(epic)
        return epic

    def land(self, epic: MemoryEpic, slug: str) -> Report:
        epic.edit(name_plan(slug), FINISHED)
        return epic.publish()

    @landing_order_cases()
    def test_no_link_to_work_that_landed_is_taken_away(
        self, published: MemoryEpic, order: tuple[str, ...]
    ) -> None:
        reports = [self.land(published, slug) for slug in order]

        steps = [step for report in reports for step in report.steps]
        assert not [step for step in steps if '--remove-blocked-by' in step.command]


class TestCloseBeforeEveryPlan:
    @pytest.fixture
    def unplanned(self) -> MemoryEpic:
        epic = open_epic(EpicState(tickets=create_tickets(), issue=name_issue(1)))
        epic.track(create_tracked(number=1))
        return epic

    def test_a_ticket_with_no_plan_is_sent_to_game_plan_and_not_to_publish(
        self, unplanned: MemoryEpic
    ) -> None:
        *tickets, _ = unplanned.close().waiting

        assert tickets == [f'ticket {slug} {NO_PLAN}' for slug in create_tickets()]


class TestCommentInATicket:
    promise = 'A capped job is not run again.'

    @pytest.fixture
    def commented(self) -> MemoryEpic:
        epic = open_epic(EpicState(tickets=create_tickets()))
        epic.edit(EPIC_PATH, (f'delivers: {self.promise}', f'delivers: Job #12 {self.promise}'))
        return epic

    def test_a_sentence_cut_by_a_comment_is_refused_at_its_line(
        self, commented: MemoryEpic
    ) -> None:
        (problem,) = commented.find_problems()
        lines = commented.texts[EPIC_PATH].splitlines()
        (number,) = (at for at, line in enumerate(lines, 1) if 'Job #12' in line)

        assert f'line {number}: " #" starts a comment' in str(problem)
