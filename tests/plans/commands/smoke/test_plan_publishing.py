"""redthread-plan publish and close: the loop from an accepted plan to its closed issue."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.factory import Plans
from red_thread_plans.issues.views import IN_STEP

from tests.params import as_params
from tests.plans.commands.cli import PlanHarness
from tests.plans.commands.loop import PublishingLoop
from tests.plans.commands.records import (
    DONE,
    edit_record,
    open_accepted_plan,
    read_issue,
    write_issue,
)
from tests.plans.document.builders import CRITERION, TITLE
from tests.plans.issues.builders import name_issue
from tests.plans.issues.hub import Pull, list_commands

if TYPE_CHECKING:
    from pathlib import Path

    from tests.casefile.commands.cli import CliRun
    from tests.casefile.launcher.children import ChildRunner
    from tests.plans.commands.cli import Terminal
    from tests.plans.issues.hub import FakeHub

ODD_TITLE = 'Cap "$HOME" at `five`, it\'s not $(id), \\ or a * & | ;'
BRANCH = 'fix/cap-retries'
UNKNOWN_ISSUE = name_issue(9)
APPROACH = ('Count the attempts beside the job', 'Store the attempts on the job')
WAITING = 'waiting:'


@dataclass(slots=True, kw_only=True, frozen=True)
class Refusal:
    name: str
    command: str
    reason: str
    edits: tuple[tuple[str, str], ...] = ()
    marks: tuple[pytest.MarkDecorator, ...] = ()


@dataclass(slots=True, kw_only=True, frozen=True)
class Unmerged:
    name: str
    reason: str
    pulls: tuple[Pull, ...] = ()
    marks: tuple[pytest.MarkDecorator, ...] = ()


def plan_refusal_cases() -> pytest.MarkDecorator:
    draft = (('status: accepted', 'status: draft'),)
    held = (('epic: null', 'epic: 20261126-stop-endless-retries'),)
    refusals = (
        Refusal(name='publish-draft', command='publish', edits=draft, reason='is a draft'),
        Refusal(name='close-draft', command='close', edits=draft, reason='is a draft'),
        Refusal(
            name='publish-ticket-of-an-epic',
            command='publish',
            edits=held,
            reason='a ticket of epic 20261126-stop-endless-retries',
        ),
        Refusal(
            name='close-ticket-of-an-epic',
            command='close',
            edits=held,
            reason='a ticket of epic 20261126-stop-endless-retries',
        ),
        Refusal(name='close-unpublished', command='close', reason='has no issue to close'),
    )
    return pytest.mark.parametrize('refusal', as_params(refusals))


def unmerged_pull_cases() -> pytest.MarkDecorator:
    pending = Pull(branch=BRANCH, base='main', state='OPEN', merged_at=None)
    abandoned = Pull(branch=BRANCH, base='main', state='CLOSED', merged_at=None)
    other = Pull(branch='fix/another', base='main')
    scenarios = (
        Unmerged(name='none', reason=f'no pull request comes from branch {BRANCH}'),
        Unmerged(name='another-branch', pulls=(other,), reason='no pull request comes from'),
        Unmerged(name='open', pulls=(pending,), reason='is still open'),
        Unmerged(name='abandoned', pulls=(abandoned,), reason='closed without merging'),
    )
    return pytest.mark.parametrize('unmerged', as_params(scenarios))


@pytest.fixture
def plan(planner: PlanHarness, grounded: Path) -> Path:
    return open_accepted_plan(planner, grounded, TITLE)


@pytest.fixture
def loop(planner: PlanHarness, hub: FakeHub, runner: ChildRunner, plan: Path) -> PublishingLoop:
    return PublishingLoop(line=planner, hub=hub, runner=runner, path=plan)


class TestFirstPublish:
    @pytest.fixture
    def odd_loop(
        self, planner: PlanHarness, hub: FakeHub, runner: ChildRunner, grounded: Path
    ) -> PublishingLoop:
        plan = open_accepted_plan(planner, grounded, ODD_TITLE)
        return PublishingLoop(line=planner, hub=hub, runner=runner, path=plan)

    def test_the_printed_commands_bring_the_issue_in_step(
        self, loop: PublishingLoop, plan: Path
    ) -> None:
        creation, settled = loop.settle('publish')
        issue = loop.hub.find_issue(read_issue(plan))

        assert [command[1:3] for command in list_commands(creation)] == [['issue', 'create']]
        assert settled == f'{IN_STEP}\n'
        assert (issue['title'], issue['state'], issue['parent']) == (TITLE, 'OPEN', None)
        assert CRITERION in issue['body']

    def test_a_title_the_shell_would_expand_arrives_unchanged(
        self, odd_loop: PublishingLoop
    ) -> None:
        odd_loop.settle('publish')

        issue = odd_loop.hub.find_issue(read_issue(odd_loop.path))
        assert issue['title'] == ODD_TITLE


class TestPublishAgain:
    @pytest.fixture
    def published(self, loop: PublishingLoop) -> PublishingLoop:
        loop.settle('publish')
        return loop

    @pytest.fixture
    def revised(self, published: PublishingLoop, plan: Path) -> PublishingLoop:
        edit_record(plan, APPROACH)
        return published

    @pytest.fixture
    def done(self, published: PublishingLoop, plan: Path) -> PublishingLoop:
        edit_record(plan, DONE, APPROACH)
        return published

    def test_publish_leaves_an_issue_that_needs_an_edit_as_it_was(
        self, revised: PublishingLoop
    ) -> None:
        before = revised.hub.read()

        assert list_commands(revised.ask('publish'))
        assert revised.hub.read() == before

    def test_a_changed_body_edits_the_same_issue(self, revised: PublishingLoop, plan: Path) -> None:
        url = read_issue(plan)

        edited, _ = revised.settle('publish')
        issues = revised.hub.read()['issues']

        assert [command[1:4] for command in list_commands(edited)] == [['issue', 'edit', url]]
        assert list(issues) == [url]
        assert APPROACH[1] in issues[url]['body']

    def test_a_done_plan_has_nothing_to_publish(self, done: PublishingLoop) -> None:
        printed = done.ask('publish')

        assert not list_commands(printed)
        assert 'nothing to publish' in printed


class TestUnreachableIssue:
    @pytest.fixture
    def misnumbered(self, plan: Path) -> Path:
        write_issue(plan, UNKNOWN_ISSUE)
        return plan

    @pytest.fixture
    def planner_without_gh(self, planner: PlanHarness, terminal: Terminal) -> PlanHarness:
        plans = Plans(gh='gh-that-is-not-installed')
        return PlanHarness(root=planner.root, terminal=terminal, plans=plans)

    def test_without_gh_the_missing_program_is_named(
        self, planner_without_gh: PlanHarness, misnumbered: Path
    ) -> None:
        result = planner_without_gh.ask('publish', misnumbered)

        assert (result.code, result.out) == (1, '')
        assert 'gh-that-is-not-installed is not on the PATH' in result.err

    def test_an_issue_github_does_not_know_is_named(
        self, planner: PlanHarness, misnumbered: Path
    ) -> None:
        result = planner.ask('publish', misnumbered)

        assert (result.code, result.out) == (1, '')
        assert f'Could not resolve to an issue or pull request: {UNKNOWN_ISSUE}' in result.err


class TestClose:
    @pytest.fixture
    def published(self, loop: PublishingLoop, plan: Path) -> PublishingLoop:
        edit_record(plan, ('branch: null', f'branch: {BRANCH}'))
        loop.settle('publish')
        return loop

    @pytest.fixture
    def merged(self, published: PublishingLoop) -> PublishingLoop:
        published.hub.add_pull(Pull(branch=BRANCH, base='main'))
        return published

    @pytest.fixture
    def finished(self, merged: PublishingLoop, plan: Path) -> PublishingLoop:
        merged.settle('close')
        edit_record(plan, DONE)
        return merged

    def close_beside(self, published: PublishingLoop, pulls: tuple[Pull, ...]) -> str:
        for pull in pulls:
            published.hub.add_pull(pull)
        return published.ask('close')

    @unmerged_pull_cases()
    def test_the_issue_stays_open_until_its_pull_request_merged(
        self, published: PublishingLoop, unmerged: Unmerged
    ) -> None:
        printed = self.close_beside(published, unmerged.pulls)

        assert not list_commands(printed)
        assert unmerged.reason in printed.partition(WAITING)[2]

    def test_close_leaves_an_issue_whose_work_landed_as_it_was(
        self, merged: PublishingLoop
    ) -> None:
        before = merged.hub.read()

        assert list_commands(merged.ask('close'))
        assert merged.hub.read() == before

    def test_the_printed_command_closes_the_issue_as_completed(
        self, merged: PublishingLoop, plan: Path
    ) -> None:
        _, settled = merged.settle('close')
        issue = merged.hub.find_issue(read_issue(plan))
        pull = merged.hub.read()['pulls'][0]['url']

        assert issue['state'] == 'CLOSED'
        assert issue['closing'] == {'reason': 'completed', 'comment': f'Merged in {pull}'}
        assert f'write status: done in {plan}' in settled

    def test_a_closed_plan_marked_done_is_in_step(self, finished: PublishingLoop) -> None:
        assert finished.ask('close') == f'{IN_STEP}\n'


class TestRefusals:
    def ask_edited(self, planner: PlanHarness, plan: Path, refusal: Refusal) -> CliRun:
        edit_record(plan, *refusal.edits)
        return planner.ask(refusal.command, plan)

    @plan_refusal_cases()
    def test_a_refusal_names_its_reason_and_writes_nothing(
        self, planner: PlanHarness, plan: Path, refusal: Refusal
    ) -> None:
        result = self.ask_edited(planner, plan, refusal)

        assert (result.code, result.out) == (1, '')
        assert refusal.reason in result.err
        assert [path.name for path in plan.parent.iterdir()] == ['plan.md']
