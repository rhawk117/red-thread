"""Closing an epic: each ticket whose pull request landed, then the epic, then nothing more."""

from typing import TYPE_CHECKING

import pytest
from red_thread_plans.issues.errors import UnacceptedPlanError, UnpublishedError

from tests.plans.epics.builders import BASE, EPIC_ID, STACK_ORDER
from tests.plans.epics.memory import DOCS, EPIC_PATH, FINISHED, create_ticket_plan, name_plan
from tests.plans.issues.builders import create_pull, name_issue, name_pull

if TYPE_CHECKING:
    from red_thread_plans.issues.domain import Report

    from tests.plans.epics.memory import MemoryEpic

EPIC_ISSUE = name_issue(1)
DOCS_ISSUE = name_issue(5)


def list_closed(report: Report) -> list[str]:
    return [step.command[3] for step in report.steps]


class TestClose:
    @pytest.fixture
    def closed_epic(self, landed_epic: MemoryEpic) -> MemoryEpic:
        landed_epic.owner.run(landed_epic.publisher.close())
        return landed_epic

    def test_a_draft_epic_is_refused(self, accepted_epic: MemoryEpic) -> None:
        accepted_epic.edit(EPIC_PATH, ('status: accepted', 'status: draft'))

        with pytest.raises(UnacceptedPlanError):
            accepted_epic.publisher.close()

    def test_an_epic_with_no_issue_is_refused(self, accepted_epic: MemoryEpic) -> None:
        with pytest.raises(UnpublishedError) as refused:
            accepted_epic.publisher.close()

        assert EPIC_ID in refused.value.label

    def test_nothing_closes_before_a_pull_request_exists(self, published_epic: MemoryEpic) -> None:
        report = published_epic.publisher.close()

        assert report.steps == ()
        *tickets, epic = (line.split()[1].rstrip(':') for line in report.waiting)
        assert (sorted(tickets), epic) == (sorted(STACK_ORDER), EPIC_ID)

    def test_a_stack_merged_from_the_top_down_closes_every_ticket_and_not_yet_the_epic(
        self, landed_epic: MemoryEpic
    ) -> None:
        report = landed_epic.publisher.close()

        assert sorted(list_closed(report)) == [name_issue(number) for number in range(2, 6)]
        assert [line.split()[1] for line in report.waiting] == [EPIC_ID]

    def test_a_ticket_merged_into_a_branch_that_has_not_landed_waits(
        self, landed_epic: MemoryEpic
    ) -> None:
        landed_epic.tracker.pulls['count-attempts'] = (
            create_pull(BASE, number=10, state='OPEN', merged_at=None),
        )

        report = landed_epic.publisher.close()

        assert list_closed(report) == [name_issue(5)]
        assert name_pull(10) in report.waiting[0]
        assert name_pull(11) in report.waiting[1]

    def test_the_epic_closes_in_the_run_after_its_tickets(self, closed_epic: MemoryEpic) -> None:
        assert list_closed(closed_epic.publisher.close()) == [EPIC_ISSUE]

    def test_a_closed_epic_that_is_marked_done_has_nothing_left(
        self, closed_epic: MemoryEpic
    ) -> None:
        closed_epic.owner.run(closed_epic.publisher.close())
        for path in (EPIC_PATH, *map(name_plan, STACK_ORDER)):
            closed_epic.edit(path, FINISHED)

        report = closed_epic.publisher.close()

        assert (report.steps, report.waiting, report.notes) == ((), (), ())

    def test_a_ticket_dropped_after_it_was_published_does_not_hold_the_epic_open(
        self, closed_epic: MemoryEpic
    ) -> None:
        closed_epic.drop('write-docs', 'not needed')
        closed_epic.tracker.pulls.pop('write-docs')

        report = closed_epic.publisher.close()

        assert list_closed(report) == [EPIC_ISSUE]
        assert report.waiting == ()


class TestCloseDoneWithoutAnIssue:
    @pytest.mark.regression
    def test_an_epic_done_without_one_has_nothing_to_close(self, accepted_epic: MemoryEpic) -> None:
        accepted_epic.edit(EPIC_PATH, FINISHED)

        report = accepted_epic.publisher.close()

        assert (report.steps, report.waiting) == ((), ())
        assert EPIC_ID in report.notes[0]

    @pytest.fixture
    def unissued_epic(self, landed_epic: MemoryEpic) -> MemoryEpic:
        landed_epic.tracker.pulls.pop(DOCS)
        landed_epic.tracker.issues.pop(DOCS_ISSUE)
        landed_epic.write_plan(create_ticket_plan(DOCS, status='done'))
        return landed_epic

    @pytest.mark.regression
    def test_a_ticket_done_without_an_issue_holds_up_neither_publish_nor_the_epic(
        self, unissued_epic: MemoryEpic
    ) -> None:
        published = unissued_epic.publish()
        tickets, epic = unissued_epic.close(), unissued_epic.close()

        assert (published.steps, published.waiting) == ((), ())
        assert sorted(list_closed(tickets)) == [name_issue(number) for number in range(2, 5)]
        assert [line.split()[1] for line in tickets.waiting] == [EPIC_ID]
        assert (list_closed(epic), epic.waiting) == ([EPIC_ISSUE], ())
