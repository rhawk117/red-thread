"""Closing an epic: each ticket whose pull request landed, then the epic, then nothing more."""

from itertools import pairwise
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.epics.errors import EpicRejectedError
from red_thread_plans.issues.errors import UnacceptedPlanError, UnpublishedError
from red_thread_plans.issues.services import CARRIER_DEPTH

from tests.plans.epics.builders import BASE, EPIC_ID, STACK_ORDER, WHY
from tests.plans.epics.memory import DOCS, EPIC_PATH, FINISHED, create_ticket_plan, name_plan
from tests.plans.epics.reports import list_closed
from tests.plans.issues.builders import create_pull, name_issue, name_pull

if TYPE_CHECKING:
    from tests.plans.epics.memory import MemoryEpic

EPIC_ISSUE = name_issue(1)
DOCS_ISSUE = name_issue(5)


class TestCloseTickets:
    @pytest.fixture
    def halted_epic(self, landed_epic: MemoryEpic) -> MemoryEpic:
        halted = create_pull(BASE, number=10, state='OPEN', merged_at=None)
        landed_epic.tracker.pulls['count-attempts'] = (halted,)
        return landed_epic

    @pytest.fixture
    def regrounded_epic(self, landed_epic: MemoryEpic) -> MemoryEpic:
        landed_epic.edit(EPIC_PATH, ('(C1.e1)', '(C1.e4)'), (WHY, WHY.replace('e2', 'e4')))
        return landed_epic

    def test_a_draft_epic_is_refused(self, draft_epic: MemoryEpic) -> None:
        with pytest.raises(UnacceptedPlanError):
            draft_epic.publisher.close()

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
        self, halted_epic: MemoryEpic
    ) -> None:
        report = halted_epic.publisher.close()

        assert list_closed(report) == [name_issue(5)]
        assert name_pull(10) in report.waiting[0]
        assert name_pull(11) in report.waiting[1]

    def test_a_retired_finding_stops_publish_and_not_close(
        self, regrounded_epic: MemoryEpic
    ) -> None:
        with pytest.raises(EpicRejectedError, match='retired'):
            regrounded_epic.publisher.publish()

        assert regrounded_epic.publisher.close().steps


class TestWorkCarriedByOtherBranches:
    def carry(self, epic: MemoryEpic, *carriers: str) -> MemoryEpic:
        for branch, base in pairwise((DOCS, *carriers, BASE)):
            epic.tracker.pulls[branch] = (create_pull(base),)
        epic.tracker.asked.clear()
        return epic

    @pytest.fixture
    def carried_epic(self, published_epic: MemoryEpic) -> MemoryEpic:
        return self.carry(published_epic, 'docs-next', 'develop')

    @pytest.fixture
    def adrift_epic(self, published_epic: MemoryEpic) -> MemoryEpic:
        return self.carry(published_epic, *(f'step-{number}' for number in range(99)))

    @pytest.fixture
    def spread_epic(self, published_epic: MemoryEpic) -> MemoryEpic:
        releases = tuple(f'release-{number}' for number in range(2 * CARRIER_DEPTH))
        carried = self.carry(published_epic, 'develop', releases[-1])
        carried.tracker.pulls['develop'] = tuple(map(create_pull, releases))
        return carried

    def test_a_ticket_that_reached_the_base_through_other_branches_is_closed(
        self, carried_epic: MemoryEpic
    ) -> None:
        assert list_closed(carried_epic.publisher.close()) == [DOCS_ISSUE]

    def test_a_ticket_carried_by_one_of_many_branches_is_closed(
        self, spread_epic: MemoryEpic
    ) -> None:
        assert list_closed(spread_epic.publisher.close()) == [DOCS_ISSUE]

    def test_branches_that_merged_one_into_the_next_are_followed_only_so_far(
        self, adrift_epic: MemoryEpic
    ) -> None:
        report = adrift_epic.publisher.close()

        followed = [asked for asked in adrift_epic.tracker.asked if asked.startswith('step-')]
        assert len(followed) == CARRIER_DEPTH - 1
        assert not report.steps


class TestCloseEpic:
    @pytest.fixture
    def closed_epic(self, landed_epic: MemoryEpic) -> MemoryEpic:
        landed_epic.close()
        return landed_epic

    @pytest.fixture
    def finished_epic(self, closed_epic: MemoryEpic) -> MemoryEpic:
        closed_epic.close()
        for path in (EPIC_PATH, *map(name_plan, STACK_ORDER)):
            closed_epic.edit(path, FINISHED)
        return closed_epic

    @pytest.fixture
    def dropped_epic(self, closed_epic: MemoryEpic) -> MemoryEpic:
        closed_epic.drop(DOCS, 'not needed')
        closed_epic.tracker.pulls.pop(DOCS)
        return closed_epic

    def test_the_epic_closes_in_the_run_after_its_tickets(self, closed_epic: MemoryEpic) -> None:
        assert list_closed(closed_epic.publisher.close()) == [EPIC_ISSUE]

    def test_a_closed_epic_that_is_marked_done_has_nothing_left(
        self, finished_epic: MemoryEpic
    ) -> None:
        report = finished_epic.publisher.close()

        assert (report.steps, report.waiting, report.notes) == ((), (), ())

    def test_a_ticket_dropped_after_it_was_published_does_not_hold_the_epic_open(
        self, dropped_epic: MemoryEpic
    ) -> None:
        report = dropped_epic.publisher.close()

        assert list_closed(report) == [EPIC_ISSUE]
        assert report.waiting == ()


class TestCloseDoneWithoutAnIssue:
    @pytest.fixture
    def done_epic(self, accepted_epic: MemoryEpic) -> MemoryEpic:
        accepted_epic.edit(EPIC_PATH, FINISHED)
        return accepted_epic

    @pytest.fixture
    def unissued_epic(self, landed_epic: MemoryEpic) -> MemoryEpic:
        landed_epic.tracker.pulls.pop(DOCS)
        landed_epic.tracker.issues.pop(DOCS_ISSUE)
        landed_epic.write_plan(create_ticket_plan(DOCS, status='done'))
        return landed_epic

    def test_an_epic_done_without_one_has_nothing_to_close(self, done_epic: MemoryEpic) -> None:
        report = done_epic.publisher.close()

        assert (report.steps, report.waiting) == ((), ())
        assert EPIC_ID in report.notes[0]

    def test_a_ticket_done_without_an_issue_holds_up_neither_publish_nor_the_epic(
        self, unissued_epic: MemoryEpic
    ) -> None:
        published = unissued_epic.publish()
        tickets, epic = unissued_epic.close(), unissued_epic.close()

        assert [step.command[2:4] for step in published.steps] == [('edit', EPIC_ISSUE)]
        assert published.waiting == ()
        assert sorted(list_closed(tickets)) == [name_issue(number) for number in range(2, 5)]
        assert [line.split()[1] for line in tickets.waiting] == [EPIC_ID]
        assert (list_closed(epic), epic.waiting) == ([EPIC_ISSUE], ())
