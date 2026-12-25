"""What later findings and missing plans do to an epic whose tickets land one by one."""

from typing import TYPE_CHECKING

import pytest
from red_thread_plans.epics.stacks import NO_PLAN
from red_thread_plans.errors import RetiredFindingError
from red_thread_plans.packaged import load_issue_wording

from tests.plans.epics.builders import create_fields
from tests.plans.epics.memory import (
    DOCS,
    EPIC_PATH,
    EpicState,
    create_ticket_plan,
    create_tickets,
    open_epic,
)
from tests.plans.issues.builders import create_tracked, name_issue

if TYPE_CHECKING:
    from red_thread_plans.domain import Status

    from tests.plans.epics.memory import MemoryEpic

RETIRED = 'C1.e4'
WHY = f'The owner set the cap when the sleep was found. ({RETIRED})'


def unlanded_status_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('status', ['draft', 'accepted'])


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

    @pytest.mark.regression
    def test_a_ticket_that_landed_keeps_the_finding_it_rested_on(self, landed: MemoryEpic) -> None:
        assert landed.find_problems() == ()

    @pytest.mark.regression
    def test_the_issue_of_the_epic_says_the_finding_was_replaced(self, landed: MemoryEpic) -> None:
        landed.publish()

        (body,) = (issue.body for issue in landed.tracker.issues.values())
        assert f'- {load_issue_wording().retired} [{RETIRED}]' in body


class TestCloseBeforeEveryPlan:
    @pytest.fixture
    def unplanned(self) -> MemoryEpic:
        epic = open_epic(EpicState(tickets=create_tickets(), issue=name_issue(1)))
        epic.track(create_tracked(number=1))
        return epic

    @pytest.mark.regression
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

    @pytest.mark.regression
    def test_a_sentence_cut_by_a_comment_is_refused_at_its_line(
        self, commented: MemoryEpic
    ) -> None:
        (problem,) = commented.find_problems()
        lines = commented.texts[EPIC_PATH].splitlines()
        (number,) = (at for at, line in enumerate(lines, 1) if 'Job #12' in line)

        assert f'line {number}: " #" starts a comment' in str(problem)
