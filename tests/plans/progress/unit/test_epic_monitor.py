"""EpicMonitor: the page it writes, when a watch ends and what a failed read does to it."""

from functools import partial
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.issues.errors import GhFailedError
from red_thread_plans.progress.domain import STATUS_PAGE, Snapshot
from red_thread_plans.progress.services import MISSED_READS

from tests.plans.epics.builders import BASE, STACK_ORDER
from tests.plans.issues.builders import create_pull
from tests.plans.progress.builders import NOW, create_event, create_open_pull, create_record
from tests.plans.progress.memory import ScriptedPause

if TYPE_CHECKING:
    from collections.abc import Callable

    from red_thread_plans.issues.domain import TrackedIssue
    from red_thread_plans.progress.domain import StatusUpdate

    from tests.plans.progress.memory import MemoryProgress

type Happening = Callable[[], object]

SECONDS = 300
COUNT = STACK_ORDER[0]


def stay() -> None:
    return None


def watch(under_way: MemoryProgress, *happenings: Happening) -> tuple[StatusUpdate, list[float]]:
    pause = ScriptedPause(happenings=iter(happenings))
    return under_way.open_monitor(pause).watch(SECONDS), pause.waited


@pytest.fixture
def open_pull(under_way: MemoryProgress) -> Happening:
    return partial(under_way.epic.tracker.pulls.update, {COUNT: (create_open_pull(),)})


class TestRefresh:
    def test_the_page_and_the_snapshot_are_written(self, under_way: MemoryProgress) -> None:
        update = under_way.open_monitor(ScriptedPause(happenings=iter(()))).refresh()

        assert update.page == under_way.pages.root.joinpath(STATUS_PAGE)
        assert COUNT in under_way.pages.files[STATUS_PAGE]
        assert under_way.snapshots.read() == Snapshot(read_at=NOW, states=update.progress.states)


class TestWatch:
    def test_a_watch_goes_on_until_a_ticket_moves_and_says_where_from(
        self, under_way: MemoryProgress, open_pull: Happening
    ) -> None:
        update, waited = watch(under_way, stay, stay, open_pull)

        assert waited == [SECONDS] * 3
        assert (update.before[COUNT], update.progress.states[COUNT]) == ('ready', 'in_review')

    def test_a_brief_that_moves_inside_a_ticket_does_not_end_it(
        self, under_way: MemoryProgress, open_pull: Happening
    ) -> None:
        records = under_way.briefs.records
        records[COUNT] = create_record(create_event('handed_out'))
        returned = create_record(create_event('handed_out'), create_event('returned', 9))

        _, waited = watch(under_way, partial(records.update, {COUNT: returned}), open_pull)

        assert len(waited) == 2

    def test_what_changed_between_two_watches_ends_the_second_at_once(
        self, under_way: MemoryProgress, open_pull: Happening
    ) -> None:
        watch(under_way, open_pull)
        under_way.epic.tracker.pulls[COUNT] = (create_pull(BASE),)

        update, waited = watch(under_way)

        assert waited == []
        assert (update.before[COUNT], update.progress.states[COUNT]) == ('in_review', 'merged')

    def test_a_finished_epic_is_not_waited_for(self, under_way: MemoryProgress) -> None:
        pulls = under_way.epic.tracker.pulls
        pulls.update({slug: (create_pull(BASE),) for slug in STACK_ORDER})
        pulls[STACK_ORDER[-1]] = (create_pull(BASE, state='CLOSED', merged_at=None),)
        watch(under_way)

        update, waited = watch(under_way)

        assert waited == []
        assert update.progress.is_finished


class TestFailedReads:
    @pytest.fixture
    def issues(self, under_way: MemoryProgress) -> dict[str, TrackedIssue]:
        return under_way.epic.tracker.issues

    @pytest.fixture
    def disconnect(self, issues: dict[str, TrackedIssue]) -> Happening:
        return issues.clear

    @pytest.fixture
    def reconnect(self, issues: dict[str, TrackedIssue]) -> Happening:
        return partial(issues.update, dict(issues))

    def test_a_watch_outlives_reads_that_fail_now_and_then(
        self,
        under_way: MemoryProgress,
        disconnect: Happening,
        reconnect: Happening,
        open_pull: Happening,
    ) -> None:
        lost = (disconnect, *(stay for _ in range(MISSED_READS - 2)), reconnect)

        update, _ = watch(under_way, *lost, *lost, open_pull)

        assert update.progress.states[COUNT] == 'in_review'
        assert len(under_way.notices.warnings) == 2 * (MISSED_READS - 1)

    def test_a_watch_ends_with_the_error_after_too_many_in_a_row(
        self, under_way: MemoryProgress, disconnect: Happening
    ) -> None:
        with pytest.raises(GhFailedError):
            watch(under_way, disconnect, *(stay for _ in range(MISSED_READS - 1)))

        assert len(under_way.notices.warnings) == MISSED_READS - 1

    def test_a_first_read_that_fails_is_an_error_at_once(
        self, under_way: MemoryProgress, disconnect: Happening
    ) -> None:
        disconnect()

        with pytest.raises(GhFailedError):
            watch(under_way)
