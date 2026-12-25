"""GhIssueTracker over a gh executable: what it reads back, and each way gh lets it down."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.issues.commands import write_creation
from red_thread_plans.issues.domain import Report
from red_thread_plans.issues.errors import GhAnswerError, GhFailedError, MissingGhError
from red_thread_plans.issues.policy import SyncPolicy
from red_thread_plans.issues.store import GhIssueTracker
from red_thread_plans.issues.views import write_report

from tests.casefile.launcher.children import ChildRunner
from tests.plans.issues.builders import create_draft, name_issue
from tests.plans.issues.hub import FakeHub, Pull

if TYPE_CHECKING:
    from pathlib import Path

    from red_thread_plans.issues.domain import IssueDraft, Step

BRANCH = 'cap-attempts'
OPEN_PULL = Pull(branch=BRANCH, base='main', state='OPEN', merged_at=None)
MERGED_PULL = Pull(branch=BRANCH, base='count-attempts', merged_at='2026-12-01T10:00:00Z')
FORKED_PULL = Pull(branch='from-a-fork', base='main', is_cross_repository=True)
COLOURED_WHEN_FORCED = r"""
if [ -n "$CLICOLOR_FORCE$GH_FORCE_TTY" ]; then
  printf '\033[1;37m[\033[m]\n'
else
  printf '[{"url":"%s","state":"OPEN","baseRefName":"main"}]\n' "$GH_HOST"
fi"""
UNKNOWN_FIELD = r"""
printf 'Unknown JSON field: "parent"\nAvailable fields:\n  assignees\n' >&2
exit 1"""


@dataclass(slots=True, kw_only=True, frozen=True)
class HubHarness:
    root: Path
    hub: FakeHub
    tracker: GhIssueTracker

    def run(self, step: Step) -> str:
        printed = write_report(Report(steps=(step,)), self.root)
        (answer,) = self.hub.run_printed(ChildRunner(cwd=self.root), printed)
        return answer

    def save_body(self, draft: IssueDraft) -> None:
        body_file = self.root.joinpath(draft.body_file)
        body_file.parent.mkdir(exist_ok=True)
        body_file.write_text(draft.body, encoding='utf-8')

    def create_issue(self, draft: IssueDraft) -> str:
        self.save_body(draft)
        return self.run(write_creation(draft))


def forced_style_cases() -> pytest.MarkDecorator:
    names = ('CLICOLOR_FORCE', 'GH_FORCE_TTY')
    return pytest.mark.parametrize('forced', [pytest.param(name, id=name) for name in names])


def install_gh(directory: Path, script: str) -> GhIssueTracker:
    program = directory.joinpath('gh')
    program.write_text(f'#!/bin/sh\n{script}\n', encoding='utf-8')
    program.chmod(0o755)
    return GhIssueTracker(root=directory, program=str(program))


def gh_unreadable_answer_cases() -> pytest.MarkDecorator:
    answers = {
        'nothing': 'true',
        'not-json': 'echo "a new release of gh is available"',
        'another-shape': 'echo "[]"',
        'missing-keys': "echo '{}'",
    }
    return pytest.mark.parametrize(
        'answering',
        [pytest.param(script, id=name) for name, script in answers.items()],
        indirect=True,
    )


@pytest.fixture
def harness(tmp_path: Path) -> HubHarness:
    hub = FakeHub(directory=tmp_path.joinpath('hub')).install()
    tracker = GhIssueTracker(root=tmp_path, program=str(hub.program))
    return HubHarness(root=tmp_path, hub=hub, tracker=tracker)


class TestReadIssue:
    title = 'Cap the job\'s attempts at "five" & log $HOME'
    body = '## Done when\n\n- A job stops.\n'

    @pytest.fixture
    def epic(self, harness: HubHarness) -> str:
        return harness.create_issue(create_draft(title='Stop endless retries'))

    @pytest.fixture
    def draft(self, harness: HubHarness, epic: str) -> IssueDraft:
        blocker = harness.create_issue(create_draft(title='Count the attempts', parent=epic))
        return create_draft(title=self.title, body=self.body, parent=epic, blocked_by=(blocker,))

    @pytest.fixture
    def issue(self, harness: HubHarness, draft: IssueDraft) -> str:
        return harness.create_issue(draft)

    @pytest.fixture
    def revised(self, harness: HubHarness, draft: IssueDraft) -> IssueDraft:
        revised = draft.replace_with(title='Cap each job', body='New text.\n', blocked_by=())
        harness.save_body(revised)
        return revised

    def test_an_issue_created_as_printed_reads_back_in_step(
        self, harness: HubHarness, draft: IssueDraft, issue: str
    ) -> None:
        tracked = harness.tracker.find_issue(issue)

        assert (tracked.url, tracked.title, tracked.is_closed) == (issue, self.title, False)
        assert tracked.blocked_by.urls == frozenset(draft.blocked_by)
        assert SyncPolicy(draft=draft, tracked=tracked).edit is None

    def test_an_issue_edited_as_printed_reads_back_in_step(
        self, harness: HubHarness, draft: IssueDraft, issue: str, revised: IssueDraft
    ) -> None:
        siblings = frozenset(draft.blocked_by)
        edit = SyncPolicy(
            draft=revised, tracked=harness.tracker.find_issue(issue), siblings=siblings
        ).edit
        assert edit is not None

        harness.run(edit)

        tracked = harness.tracker.find_issue(issue)
        assert tracked.title == revised.title
        assert SyncPolicy(draft=revised, tracked=tracked, siblings=siblings).edit is None

    def test_an_issue_with_no_parent_reads_back_without_one(
        self, harness: HubHarness, epic: str
    ) -> None:
        tracked = harness.tracker.find_issue(epic)

        assert (tracked.parent, tracked.blocked_by.urls) == (None, frozenset())

    def test_an_unknown_issue_is_refused_with_what_gh_said(self, harness: HubHarness) -> None:
        unknown = name_issue(404)

        with pytest.raises(GhFailedError, match='Could not resolve') as refused:
            harness.tracker.find_issue(unknown)

        assert refused.value.command.startswith(f'gh issue view {unknown}')


class TestReadPulls:
    @pytest.fixture
    def stocked(self, harness: HubHarness) -> HubHarness:
        harness.hub.add_pull(OPEN_PULL)
        harness.hub.add_pull(Pull(branch='another-branch', base='main'))
        harness.hub.add_pull(MERGED_PULL)
        harness.hub.add_pull(FORKED_PULL)
        return harness

    def test_the_pull_requests_of_the_branch_alone_come_back(self, stocked: HubHarness) -> None:
        pulls = stocked.tracker.list_pulls(BRANCH)

        assert [(pull.state, pull.base_ref_name, pull.merged_at) for pull in pulls] == [
            ('OPEN', 'main', None),
            ('MERGED', 'count-attempts', datetime(2026, 12, 1, 10, tzinfo=UTC)),
        ]

    def test_a_branch_with_no_pull_request_has_none(self, stocked: HubHarness) -> None:
        assert stocked.tracker.list_pulls('nowhere') == ()

    def test_a_pull_request_of_a_fork_is_told_apart(self, stocked: HubHarness) -> None:
        (own, _), (forked,) = map(stocked.tracker.list_pulls, (BRANCH, FORKED_PULL.branch))

        assert (own.is_cross_repository, forked.is_cross_repository) == (False, True)

    def test_the_default_branch_is_the_one_the_repository_names(self, harness: HubHarness) -> None:
        assert harness.tracker.get_default_branch() == 'main'


class TestUnreadableGh:
    issue = name_issue(1)

    @pytest.fixture
    def absent(self, tmp_path: Path) -> GhIssueTracker:
        return GhIssueTracker(root=tmp_path, program=str(tmp_path.joinpath('gh')))

    @pytest.fixture
    def answering(self, tmp_path: Path, request: pytest.FixtureRequest) -> GhIssueTracker:
        return install_gh(tmp_path, request.param)

    @pytest.fixture
    def silent(self, tmp_path: Path) -> GhIssueTracker:
        return install_gh(tmp_path, 'exit 4')

    @pytest.fixture
    def outdated(self, tmp_path: Path) -> GhIssueTracker:
        return install_gh(tmp_path, UNKNOWN_FIELD)

    @pytest.fixture
    def locating(self, tmp_path: Path) -> GhIssueTracker:
        return install_gh(
            tmp_path,
            'echo "[{\\"url\\":\\"$PWD\\",\\"state\\":\\"OPEN\\",\\"baseRefName\\":\\"main\\"}]"',
        )

    def test_a_gh_that_is_not_installed_is_named(self, absent: GhIssueTracker) -> None:
        with pytest.raises(MissingGhError, match='not on the PATH') as refused:
            absent.find_issue(self.issue)

        assert refused.value.program == absent.program

    @gh_unreadable_answer_cases()
    def test_an_answer_of_another_shape_is_refused(self, answering: GhIssueTracker) -> None:
        with pytest.raises(GhAnswerError, match='cannot be read') as refused:
            answering.find_issue(self.issue)

        assert refused.value.command.startswith(f'gh issue view {self.issue}')
        assert 'older' not in str(refused.value)

    def test_a_gh_that_lacks_a_field_is_too_old(self, outdated: GhIssueTracker) -> None:
        with pytest.raises(GhFailedError, match=r'older than 2\.94\.0.*Unknown JSON field'):
            outdated.find_issue(self.issue)

    def test_a_failure_without_a_word_still_names_the_command(self, silent: GhIssueTracker) -> None:
        with pytest.raises(GhFailedError, match=r'^gh pr list .* failed: it printed no reason'):
            silent.list_pulls(BRANCH)

    def test_gh_is_asked_from_the_repository_root(self, locating: GhIssueTracker) -> None:
        (pull,) = locating.list_pulls(BRANCH)

        assert pull.url == str(locating.root)


class TestForcedStyle:
    @pytest.fixture
    def styled(self, tmp_path: Path, forced: str) -> GhIssueTracker:
        program = install_gh(tmp_path, COLOURED_WHEN_FORCED).program
        environment = {forced: '1', 'GH_HOST': 'github.example.com'}
        return GhIssueTracker(root=tmp_path, program=program, environment=environment)

    @forced_style_cases()
    def test_a_forced_style_does_not_reach_gh(self, styled: GhIssueTracker) -> None:
        (pull,) = styled.list_pulls(BRANCH)

        assert pull.url == styled.environment['GH_HOST']
