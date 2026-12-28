"""redthread-brief add and check: a ticket is cut into briefs, and a bad cut is refused."""

from typing import TYPE_CHECKING

import pytest
from red_thread_plans.briefs.views import ORDER

from tests.plans.briefs.builders import AGENT, FIRST, write_brief_file
from tests.plans.commands.loop import PublishingLoop
from tests.plans.commands.records import REVISED, TOP_TITLE, edit_record, read_issue

if TYPE_CHECKING:
    from pathlib import Path

    from tests.casefile.launcher.children import ChildRunner
    from tests.plans.commands.cli import BriefHarness, EpicHarness
    from tests.plans.commands.records import StackedEpic
    from tests.plans.issues.hub import FakeHub

SECOND = 'Stop the job at the cap'
SECOND_FILE = ('owns: []', 'owns: ["src/worker.py"]')


@pytest.fixture
def second(briefs: BriefHarness, ticket: Path, first: Path) -> Path:
    path = briefs.add(ticket, SECOND)
    write_brief_file(
        first, ('owns: []', 'owns: ["src/queue.py"]'), ('agent: null', f'agent: {AGENT}')
    )
    write_brief_file(path, SECOND_FILE, ('meets: [1]', 'meets: []'))
    return path


class TestTicketOfAnEpic:
    @pytest.fixture
    def published(
        self, epics: EpicHarness, hub: FakeHub, runner: ChildRunner, stacked: StackedEpic
    ) -> StackedEpic:
        loop = PublishingLoop(line=epics, hub=hub, runner=runner, path=stacked.epic)
        loop.settle('publish')
        return stacked

    def test_its_place_in_the_stack_is_printed(
        self, briefs: BriefHarness, published: StackedEpic
    ) -> None:
        pulled = briefs.pull(read_issue(published.top))

        assert f'"{TOP_TITLE}"' in pulled.out
        assert f'cut from `{published.bottom.parent.name}`' in pulled.out
        assert f'epic: {published.epic.parent.name}, worktree queue' in pulled.out
        assert 'owns: `src/queue.py`' in pulled.out
        assert f'GitHub says it waits for {read_issue(published.bottom)}' in pulled.out

    def test_a_brief_stays_inside_what_the_ticket_owns(
        self, briefs: BriefHarness, published: StackedEpic
    ) -> None:
        ticket = briefs.open(read_issue(published.bottom))
        write_brief_file(briefs.add(ticket, FIRST), SECOND_FILE)

        checked = briefs.check(ticket)

        assert (checked.code, checked.out) == (1, '')
        assert 'T1: owns lists src/worker.py, and the ticket may change only src/queue.py' in (
            checked.err
        )

    def test_the_issue_of_the_epic_is_no_ticket(
        self, briefs: BriefHarness, published: StackedEpic
    ) -> None:
        pulled = briefs.pull(read_issue(published.epic))

        assert (pulled.code, pulled.out) == (1, '')
        assert 'not the issue of the epic' in pulled.err


class TestBriefs:
    def test_briefs_are_numbered_in_the_order_they_are_added(
        self, first: Path, second: Path
    ) -> None:
        assert (first.name, second.name) == ('T1.md', 'T2.md')

    def test_a_fresh_brief_names_everything_left_to_write(
        self, briefs: BriefHarness, ticket: Path, first: Path
    ) -> None:
        checked = briefs.check(ticket)

        assert (checked.code, checked.out) == (1, '')
        assert all(
            f'{first.stem}: {fault}' in checked.err
            for fault in ('acceptance is empty', 'verify is not set', 'line')
        )
        assert 'no brief meets criterion 1 of the ticket' in checked.err

    @pytest.mark.usefixtures('second')
    def test_written_briefs_pass_and_print_what_can_run_at_the_same_time(
        self, briefs: BriefHarness, ticket: Path
    ) -> None:
        checked = briefs.check(ticket.parent)

        assert (checked.code, checked.err) == (0, '')
        assert checked.out.splitlines() == [
            f'checked {ticket.parent}: briefs: 2, criteria met: 1 of 1',
            ORDER,
            f'1. T1 ({AGENT}), T2 (no agent yet)',
        ]

    def test_a_brief_that_waits_comes_on_a_later_line(
        self, briefs: BriefHarness, ticket: Path, second: Path
    ) -> None:
        edit_record(
            second, ('depends_on: []', 'depends_on: [T1]'), ('owns: ["src/worker.py"]', 'owns: []')
        )

        assert briefs.check(ticket).out.splitlines()[-2:] == [
            f'1. T1 ({AGENT})',
            '2. T2 (no agent yet, changes no file)',
        ]

    @pytest.mark.usefixtures('second')
    def test_a_revision_of_the_ticket_sends_each_brief_back(
        self, briefs: BriefHarness, publishing: PublishingLoop, ticket: Path, issue: str
    ) -> None:
        edit_record(publishing.path, REVISED)
        publishing.settle('publish')
        briefs.pull(issue)

        checked = briefs.check(ticket)

        assert checked.code == 1
        assert checked.err.count('was cut from revision 1, and the ticket is at revision 2') == 2


class TestRefusedBriefs:
    def test_a_brief_nobody_would_hand_out_is_named(
        self, briefs: BriefHarness, ticket: Path, second: Path
    ) -> None:
        second.rename(second.with_name('t2.md'))

        assert 't2.md is not named after a task' in briefs.check(ticket).err

    def test_a_field_that_cannot_be_read_says_what_to_write(
        self, briefs: BriefHarness, ticket: Path, first: Path
    ) -> None:
        edit_record(first, ('meets: []', 'meets: all'))

        checked = briefs.check(ticket)

        assert 'T1: the brief cannot be read: line ' in checked.err
        assert 'such as meets: [1, 3]' in checked.err

    def test_a_ticket_without_a_brief_is_told_to_add_one(
        self, briefs: BriefHarness, ticket: Path
    ) -> None:
        assert 'Run redthread-brief add' in briefs.check(ticket).err

    def test_a_ticket_that_was_not_pulled_is_told_to_pull_it(self, briefs: BriefHarness) -> None:
        missing = briefs.home.joinpath('20261126-cap-retries', 'ticket.md')

        assert 'Run redthread-brief pull first' in briefs.check(missing).err

    def test_a_brief_is_not_a_ticket(self, briefs: BriefHarness, first: Path, plan: Path) -> None:
        assert 'is not where pull writes a ticket' in briefs.check(first).err
        assert 'is not where pull writes a ticket' in briefs.check(plan).err

    def test_a_ticket_edited_by_hand_is_pulled_again(
        self, briefs: BriefHarness, ticket: Path
    ) -> None:
        edit_record(ticket, ('red-thread/ticket@1', 'red-thread/ticket@9'))

        assert 'run redthread-brief pull again' in briefs.check(ticket).err

    def test_a_title_that_is_another_option_is_refused(
        self, briefs: BriefHarness, ticket: Path
    ) -> None:
        result = briefs.run('add', '--title', '--ticket', str(ticket))

        assert result.code != 0
        assert not tuple(ticket.parent.glob('T*.md'))
