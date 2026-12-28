"""redthread-epic status and watch: a published stack from its first brief to its last merge."""

from functools import partial
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.epics.factory import Epics
from red_thread_plans.progress.domain import EVENT_FILE, STATUS_PAGE

from tests.codec import JSON
from tests.plans.commands.cli import EpicHarness
from tests.plans.commands.loop import PublishingLoop
from tests.plans.commands.records import ACCEPTED, BOTTOM, TOP, edit_record, read_issue
from tests.plans.epics.builders import BASE
from tests.plans.issues.hub import HubCommit, Pull
from tests.plans.progress.builders import create_event
from tests.plans.progress.memory import ScriptedPause

if TYPE_CHECKING:
    from pathlib import Path

    from red_thread_plans.factory import Plans

    from tests.casefile.launcher.children import ChildRunner
    from tests.plans.commands.cli import Terminal
    from tests.plans.commands.records import StackedEpic
    from tests.plans.issues.hub import FakeHub

ROW = '| '


def interval_cases() -> pytest.MarkDecorator:
    intervals = (
        pytest.param((), 300, id='by-default'),
        pytest.param(('--every', '2'), 120, id='chosen'),
    )
    return pytest.mark.parametrize(('options', 'seconds'), intervals)


@pytest.fixture
def published(
    epics: EpicHarness, hub: FakeHub, runner: ChildRunner, stacked: StackedEpic
) -> StackedEpic:
    PublishingLoop(line=epics, hub=hub, runner=runner, path=stacked.epic).settle('publish')
    return stacked


@pytest.fixture
def bottom_open(published: StackedEpic) -> Pull:
    return Pull(
        branch=published.bottom.parent.name,
        base=BASE,
        state='OPEN',
        merged_at=None,
        commits=(HubCommit(sha='a1', message='feat: count (T1)'),),
    )


def read_rows(printed: str) -> dict[str, list[str]]:
    rows = (line.strip('| ').split(' | ') for line in printed.splitlines() if line.startswith(ROW))
    return {cells[0]: cells[1:] for cells in rows}


def name_row(slug: str, plan: Path) -> str:
    return f'[{slug}]({read_issue(plan)})'


class TestStatus:
    def test_a_published_epic_shows_what_is_ready_and_what_waits(
        self, epics: EpicHarness, published: StackedEpic
    ) -> None:
        result = epics.ask('status', published.epic)

        rows = read_rows(result.out)
        page = published.epic.with_name(STATUS_PAGE)
        assert (result.code, result.err) == (0, '')
        assert result.out.startswith(f'wrote {page}\n')
        assert rows[name_row(BOTTOM, published.bottom)][0] == 'ready to start'
        assert rows[name_row(TOP, published.top)][0] == f'waits for {BOTTOM}'
        assert BOTTOM in page.read_text(encoding='utf-8')

    def test_a_ticket_in_review_shows_how_long_it_was_built(
        self, epics: EpicHarness, hub: FakeHub, published: StackedEpic, bottom_open: Pull
    ) -> None:
        hub.add_pull(bottom_open)

        rows = read_rows(epics.ask('status', published.epic).out)

        state, building, *_ = rows[name_row(BOTTOM, published.bottom)]
        assert state.startswith('in review, [#')
        assert building == '1 h'
        assert rows[name_row(TOP, published.top)][0] == 'ready to start'

    def test_a_brief_the_hook_logged_is_shown_as_running(
        self, epics: EpicHarness, published: StackedEpic
    ) -> None:
        log = epics.root.joinpath('.red-thread', 'briefs', published.bottom.parent.name, EVENT_FILE)
        log.parent.mkdir(parents=True)
        events = (create_event('handed_out'), create_event('launched', 1))
        log.write_text('\n'.join(map(JSON.encode_text, events)), encoding='utf-8')

        printed = epics.ask('status', published.epic).out

        assert f'## Briefs of {BOTTOM}' in printed
        assert read_rows(printed)['T1'][0] == 'running'

    def test_an_epic_with_a_fault_is_refused_and_no_page_is_written(
        self, epics: EpicHarness, published: StackedEpic
    ) -> None:
        edit_record(published.epic, ('base: main', 'base: ""'))

        result = epics.ask('status', published.epic)

        assert (result.code, result.out) == (1, '')
        assert not published.epic.with_name(STATUS_PAGE).exists()

    def test_a_draft_epic_can_be_read_too(self, epics: EpicHarness, published: StackedEpic) -> None:
        accepted, draft = reversed(ACCEPTED)
        edit_record(published.epic, (accepted, draft))

        assert epics.ask('status', published.epic).code == 0


class TestWatch:
    def watch(
        self, plans: Plans, terminal: Terminal, pause: ScriptedPause, epic: Path, *options: str
    ) -> str:
        harness = EpicHarness(
            root=epic.parents[3], terminal=terminal, epics=Epics(plans=plans, pause=pause)
        )
        result = harness.run('watch', '--epic', str(epic), *options)
        assert (result.code, result.err) == (0, '')
        return result.out

    @interval_cases()
    def test_a_watch_ends_when_a_pull_request_opens_and_names_the_ticket(
        self,
        plans: Plans,
        terminal: Terminal,
        hub: FakeHub,
        published: StackedEpic,
        bottom_open: Pull,
        options: tuple[str, ...],
        seconds: int,
    ) -> None:
        pause = ScriptedPause(happenings=iter((partial(hub.add_pull, bottom_open),)))

        printed = self.watch(plans, terminal, pause, published.epic, *options)

        assert pause.waited == [seconds]
        assert f'{BOTTOM}: in review, was ready to start\n' in printed
        assert f'{TOP}: ready to start, was waiting\n' in printed

    def test_a_time_below_a_minute_is_refused(
        self, epics: EpicHarness, published: StackedEpic
    ) -> None:
        result = epics.run('watch', '--epic', str(published.epic), '--every', '0')

        assert result.code != 0
        assert '--every' in result.err
