"""redthread-epic publish: an epic and its two-ticket stack, from accepted files to GitHub."""

from operator import attrgetter
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.epics.factory import Epics
from red_thread_plans.factory import Plans
from red_thread_plans.issues.views import IN_STEP

from tests.plans.commands.cli import EpicHarness
from tests.plans.commands.loop import PublishingLoop, find_changed
from tests.plans.commands.records import (
    ACCEPTED,
    BOTTOM,
    BOTTOM_TITLE,
    REVISED,
    TOP,
    TOP_TITLE,
    drop_ticket,
    edit_record,
    read_issue,
)
from tests.plans.epics.builders import TITLE
from tests.plans.issues.hub import list_commands

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from tests.casefile.launcher.children import ChildRunner
    from tests.plans.commands.cli import Terminal
    from tests.plans.commands.records import StackedEpic
    from tests.plans.issues.hub import FakeHub

type PickRecord = Callable[[StackedEpic], Path]

REASON = 'The queue counts "attempts" already, for $0'


def epic_record_cases() -> pytest.MarkDecorator:
    names = ('epic', 'bottom', 'top')
    return pytest.mark.parametrize(
        'pick', [pytest.param(attrgetter(name), id=name) for name in names]
    )


@pytest.fixture
def loop(
    epics: EpicHarness, hub: FakeHub, runner: ChildRunner, stacked: StackedEpic
) -> PublishingLoop:
    return PublishingLoop(line=epics, hub=hub, runner=runner, path=stacked.epic)


@pytest.fixture
def published(loop: PublishingLoop) -> PublishingLoop:
    loop.settle('publish')
    return loop


class TestFirstPublish:
    @pytest.fixture
    def unplanned(self, loop: PublishingLoop, stacked: StackedEpic) -> PublishingLoop:
        edit_record(stacked.epic, (f'plan: {stacked.bottom.parent.name}', 'plan: null'))
        edit_record(stacked.bottom, (f'epic: {stacked.epic.parent.name}', 'epic: null'))
        return loop

    def test_the_epic_comes_first_and_its_tickets_wait_for_its_issue(
        self, loop: PublishingLoop
    ) -> None:
        before = loop.hub.read()

        printed = loop.ask('publish')
        waiting = printed.partition('waiting:')[2]

        assert [command[4] for command in list_commands(printed)] == [TITLE]
        assert all(
            f"ticket {slug} goes under the epic's issue" in waiting for slug in (BOTTOM, TOP)
        )
        assert loop.hub.read() == before

    def test_tickets_are_created_from_the_bottom_of_their_stack(
        self, loop: PublishingLoop, stacked: StackedEpic
    ) -> None:
        _, creations, *_ = loop.settle('publish')

        commands = list_commands(creations)
        assert [command[4] for command in commands] == [BOTTOM_TITLE, TOP_TITLE]
        assert {command[-2:] for command in map(tuple, commands)} == {
            ('--parent', read_issue(stacked.epic))
        }

    def test_the_stack_ends_under_its_epic_with_its_dependency_linked(
        self, published: PublishingLoop, stacked: StackedEpic
    ) -> None:
        epic, bottom, top = map(read_issue, stacked.records)
        issues = published.hub.read()['issues']
        placed = {
            url: (issue['title'], issue['parent'], issue['blockedBy'])
            for url, issue in issues.items()
        }

        assert placed == {
            epic: (TITLE, None, []),
            bottom: (BOTTOM_TITLE, epic, []),
            top: (TOP_TITLE, epic, [bottom]),
        }

    def test_a_ticket_is_told_the_branch_it_is_cut_from(
        self, published: PublishingLoop, stacked: StackedEpic
    ) -> None:
        bottom, top = (
            published.hub.find_issue(read_issue(plan))['body']
            for plan in (stacked.bottom, stacked.top)
        )

        assert 'cut from `main`' in bottom
        assert f'cut from `{stacked.bottom.parent.name}`' in top

    def test_a_slug_leads_from_any_issue_to_the_issue_of_its_ticket(
        self, published: PublishingLoop, stacked: StackedEpic
    ) -> None:
        epic, bottom, top = (
            published.hub.find_issue(read_issue(record))['body'] for record in stacked.records
        )

        assert f'`{BOTTOM}` (#{read_issue(stacked.bottom).rpartition("/")[2]})' in epic
        assert f'`{TOP}` (#{read_issue(stacked.top).rpartition("/")[2]})' in epic
        assert f'ticket `{BOTTOM}`, 1 of 2 in its stack' in bottom
        assert f'ticket `{TOP}`, 2 of 2 in its stack' in top

    def test_a_ticket_with_no_plan_holds_back_the_ticket_on_top_of_it(
        self, unplanned: PublishingLoop
    ) -> None:
        *_, settled = unplanned.settle('publish')

        assert len(unplanned.hub.read()['issues']) == 1
        assert f'ticket {BOTTOM} has no plan yet' in settled
        assert f'ticket {TOP} is stacked on {BOTTOM}, which has no plan yet' in settled


class TestPublishAgain:
    @pytest.fixture
    def late_top(self, loop: PublishingLoop, stacked: StackedEpic) -> PublishingLoop:
        draft, accepted = ACCEPTED
        edit_record(stacked.top, (accepted, draft))
        loop.settle('publish')
        edit_record(stacked.top, ACCEPTED)
        return loop

    @pytest.fixture
    def revised(self, published: PublishingLoop, stacked: StackedEpic) -> PublishingLoop:
        for record in stacked.records:
            edit_record(record, REVISED)
        return published

    def list_changed_by_revising(self, published: PublishingLoop, record: Path) -> list[str]:
        before = published.hub.read()['issues']
        edit_record(record, REVISED)
        published.settle('publish')
        return find_changed(before, published.hub.read()['issues'])

    def test_a_published_epic_is_in_step(self, published: PublishingLoop) -> None:
        assert published.ask('publish') == f'{IN_STEP}\n'

    def test_a_ticket_accepted_later_is_created_with_its_dependency(
        self, late_top: PublishingLoop, stacked: StackedEpic
    ) -> None:
        creation, *_ = late_top.settle('publish')
        top = late_top.hub.find_issue(read_issue(stacked.top))

        assert [command[4] for command in list_commands(creation)] == [TOP_TITLE]
        assert top['blockedBy'] == [read_issue(stacked.bottom)]

    def test_publish_leaves_issues_that_need_an_edit_as_they_were(
        self, revised: PublishingLoop, stacked: StackedEpic
    ) -> None:
        before = revised.hub.read()

        commands = list_commands(revised.ask('publish'))

        assert [command[1:4] for command in commands] == [
            ['issue', 'edit', read_issue(record)] for record in stacked.records
        ]
        assert revised.hub.read() == before

    @epic_record_cases()
    def test_a_revision_changes_only_its_own_issue(
        self, published: PublishingLoop, stacked: StackedEpic, pick: PickRecord
    ) -> None:
        record = pick(stacked)

        changed = self.list_changed_by_revising(published, record)

        assert changed == [read_issue(record)]
        assert 'revision 2' in published.hub.find_issue(changed[0])['body']


class TestDroppedTicket:
    @pytest.fixture
    def without_top(self, published: PublishingLoop, stacked: StackedEpic) -> PublishingLoop:
        drop_ticket(stacked.epic, stacked.top, REASON)
        published.settle('publish')
        return published

    @pytest.fixture
    def without_bottom(self, published: PublishingLoop, stacked: StackedEpic) -> PublishingLoop:
        edit_record(stacked.epic, (f'after:\n- {BOTTOM}\n', 'after: []\n'))
        drop_ticket(stacked.epic, stacked.bottom, REASON)
        published.settle('publish')
        return published

    def test_a_dropped_ticket_is_closed_as_not_planned_and_leaves_the_epic(
        self, without_top: PublishingLoop, stacked: StackedEpic
    ) -> None:
        epic, bottom, top = (
            without_top.hub.find_issue(read_issue(record)) for record in stacked.records
        )

        assert (epic['state'], bottom['state'], top['state']) == ('OPEN', 'OPEN', 'CLOSED')
        assert top['closing'] == {'reason': 'not planned', 'comment': REASON}
        assert BOTTOM in epic['body']
        assert TOP not in epic['body']

    def test_the_ticket_above_a_dropped_one_moves_down_and_loses_its_link(
        self, without_bottom: PublishingLoop, stacked: StackedEpic
    ) -> None:
        bottom, top = (
            without_bottom.hub.find_issue(read_issue(plan))
            for plan in (stacked.bottom, stacked.top)
        )

        assert (bottom['state'], top['state']) == ('CLOSED', 'OPEN')
        assert top['blockedBy'] == []
        assert 'cut from `main`' in top['body']


class TestWithoutGh:
    @pytest.fixture
    def epics_without_gh(self, epics: EpicHarness, terminal: Terminal) -> EpicHarness:
        plans = Plans(gh='gh-that-is-not-installed')
        return EpicHarness(root=epics.root, terminal=terminal, epics=Epics(plans=plans))

    @pytest.mark.usefixtures('published')
    def test_the_missing_program_is_named(
        self, epics_without_gh: EpicHarness, stacked: StackedEpic
    ) -> None:
        result = epics_without_gh.ask('publish', stacked.epic)

        assert (result.code, result.out) == (1, '')
        assert 'gh-that-is-not-installed is not on the PATH' in result.err
