"""ProgressReader: the plans, GitHub, git and the briefs of an epic read into one status."""

from datetime import timedelta
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.progress.domain import BriefRecord

from tests.plans.epics.builders import BASE, STACK_BASES, STACK_ORDER, TITLE
from tests.plans.epics.memory import DOCS, EPIC_PATH, FINISHED, name_plan
from tests.plans.issues.builders import create_pull
from tests.plans.progress.builders import (
    LATER,
    create_commit,
    create_event,
    create_open_pull,
    create_pull_commit,
    create_record,
    tell_time,
)

if TYPE_CHECKING:
    from red_thread_plans.issues.domain import PullRequest
    from red_thread_plans.progress.domain import Commit, EpicProgress, TicketProgress

    from tests.plans.progress.memory import MemoryProgress

COUNT, CAP, LOG, _ = STACK_ORDER
SECRET = 'ghp_' + 'a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8'


GIVEN_UP = create_pull(BASE, state='CLOSED', merged_at=None, closed_at=tell_time(-7 * 24 * LATER))


CLOSED = GIVEN_UP.replace_with(closed_at=tell_time(1))


def earlier_work_cases() -> pytest.MarkDecorator:
    works = (
        pytest.param((), (), id='nothing'),
        pytest.param((create_commit(),), (), id='a-commit'),
        pytest.param((), (GIVEN_UP,), id='a-pull-request-before-the-plan'),
        pytest.param((create_commit(minutes=5),), (CLOSED,), id='a-commit-after-a-pull-request'),
    )
    return pytest.mark.parametrize(('commits', 'pulls'), works)


def find_ticket(progress: EpicProgress, slug: str) -> TicketProgress:
    return next(ticket for ticket in progress.tickets if ticket.slug == slug)


class TestPublishedEpic:
    def test_the_lowest_tickets_are_ready_and_the_rest_wait(
        self, under_way: MemoryProgress
    ) -> None:
        progress = under_way.reader.read()

        assert progress.states == {COUNT: 'ready', CAP: 'waiting', LOG: 'waiting', DOCS: 'ready'}
        assert find_ticket(progress, LOG).waits_for == CAP
        assert not progress.is_finished

    def test_a_ticket_with_an_open_pull_request_lets_the_next_one_start(
        self, under_way: MemoryProgress
    ) -> None:
        under_way.epic.tracker.pulls[COUNT] = (create_open_pull(),)

        states = under_way.reader.read().states

        assert (states[COUNT], states[CAP], states[LOG]) == ('in_review', 'ready', 'waiting')

    def test_a_dropped_ticket_is_left_out(self, under_way: MemoryProgress) -> None:
        under_way.epic.drop(DOCS, 'the owner writes them')

        assert DOCS not in under_way.reader.read().states

    @earlier_work_cases()
    def test_a_closed_issue_ends_its_ticket_whatever_was_done_before(
        self, under_way: MemoryProgress, commits: tuple[Commit, ...], pulls: tuple[PullRequest, ...]
    ) -> None:
        url = find_ticket(under_way.reader.read(), DOCS).issue
        assert url is not None
        issues = under_way.epic.tracker.issues
        issues[url] = issues[url].replace_with(state='CLOSED')
        under_way.commits.branches[DOCS] = commits
        under_way.epic.tracker.pulls[DOCS] = pulls

        ticket = find_ticket(under_way.reader.read(), DOCS)

        assert (ticket.state, ticket.pull) == ('closed', None)

    def test_a_pull_request_given_up_before_the_plan_does_not_end_its_ticket(
        self, under_way: MemoryProgress
    ) -> None:
        under_way.epic.tracker.pulls[DOCS] = (GIVEN_UP,)

        assert under_way.reader.read().states[DOCS] == 'ready'


class TestStartedTickets:
    def test_a_brief_handed_out_starts_its_ticket(self, under_way: MemoryProgress) -> None:
        under_way.briefs.records[COUNT] = create_record(create_event('handed_out'), T1='Count')

        ticket = find_ticket(under_way.reader.read(), COUNT)

        assert (ticket.state, ticket.building) == ('building', timedelta(minutes=LATER))
        assert [(task.title, task.state) for task in ticket.tasks] == [('Count', 'handed_out')]

    def test_a_local_commit_starts_its_ticket_and_github_is_not_asked_for_more(
        self, under_way: MemoryProgress
    ) -> None:
        under_way.commits.branches[COUNT] = (create_commit(),)
        under_way.pushed[COUNT] = (create_commit(sha='b2'),)

        assert under_way.reader.read().states[COUNT] == 'building'
        assert under_way.compared == []

    def test_a_branch_only_github_has_is_read_from_there(self, under_way: MemoryProgress) -> None:
        under_way.pushed[COUNT] = (create_commit(),)

        assert under_way.reader.read().states[COUNT] == 'building'
        assert under_way.compared == [f'{BASE}...{COUNT}']

    def test_github_is_asked_when_the_branch_here_holds_only_the_work_below(
        self, under_way: MemoryProgress
    ) -> None:
        shared, own = create_commit(), create_commit(minutes=30, sha='b2')
        under_way.commits.branches.update({COUNT: (shared,), CAP: (shared,)})
        under_way.pushed[CAP] = (own, shared)

        ticket = find_ticket(under_way.reader.read(), CAP)

        assert (ticket.state, ticket.building) == ('building', timedelta(minutes=LATER - 30))
        assert under_way.compared == [f'{BASE}...{CAP}']

    def test_the_commits_of_a_pull_request_time_the_building(
        self, under_way: MemoryProgress
    ) -> None:
        commits = (create_pull_commit('feat: count (T1)'),)
        pull = create_open_pull(minutes=20, commits=commits)
        under_way.epic.tracker.pulls[COUNT] = (pull,)

        ticket = find_ticket(under_way.reader.read(), COUNT)

        assert (ticket.building, ticket.review) == (timedelta(minutes=20), timedelta(minutes=40))

    def test_work_of_the_ticket_below_does_not_start_the_one_above(
        self, under_way: MemoryProgress
    ) -> None:
        shared = create_commit()
        under_way.commits.branches.update({COUNT: (shared,), CAP: (shared,)})

        states = under_way.reader.read().states

        assert (states[COUNT], states[CAP]) == ('building', 'waiting')


class TestFinishedEpic:
    @pytest.fixture
    def merged(self, under_way: MemoryProgress) -> MemoryProgress:
        placed = zip(STACK_ORDER, STACK_BASES, strict=True)
        for number, (slug, base) in enumerate(placed, 10):
            pull = create_pull(BASE if base == COUNT else base, number=number)
            under_way.epic.tracker.pulls[slug] = (pull,)
        return under_way

    def test_an_epic_is_finished_once_every_ticket_has_landed(self, merged: MemoryProgress) -> None:
        assert merged.reader.read().is_finished

    def test_an_epic_marked_done_can_still_be_read(self, merged: MemoryProgress) -> None:
        for path in (EPIC_PATH, *map(name_plan, STACK_ORDER)):
            merged.epic.edit(path, FINISHED)

        assert set(merged.reader.read().states.values()) == {'merged'}


class TestSecrets:
    def test_a_secret_in_the_title_of_a_brief_is_not_shown(self, under_way: MemoryProgress) -> None:
        under_way.briefs.records[COUNT] = BriefRecord(titles={'T1': f'Use {SECRET}'})

        (task,) = find_ticket(under_way.reader.read(), COUNT).tasks

        assert SECRET not in task.title
        assert task.title.startswith('Use ')

    def test_a_secret_in_the_title_of_the_epic_is_not_shown(
        self, under_way: MemoryProgress
    ) -> None:
        under_way.epic.edit(EPIC_PATH, (f'title: {TITLE}', f'title: Use {SECRET}'))

        title = under_way.reader.read().title

        assert SECRET not in title
        assert title.startswith('Use ')
