"""GhWorkTracker: pull requests, branches and commits read through a stand-in for gh."""

from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.issues.domain import MergeCommit
from red_thread_plans.issues.errors import GhFailedError
from red_thread_plans.issues.store import GhIssueTracker
from red_thread_plans.progress.policy import name_committed_tasks
from red_thread_plans.progress.schemas import create_pulled_commit
from red_thread_plans.progress.store import PULL_FIELDS, GhWorkTracker, WorkTracker

from tests.plans.issues.hub import FakeHub, HubCommit, Pull

if TYPE_CHECKING:
    from pathlib import Path

BRANCH = 'feat/cap-attempts'
COMMIT = HubCommit(sha='a1', message='feat: count (T1)\n\nAnd T2.', date='2026-12-01T08:30:00Z')
AUTHORED_AT = datetime(2026, 12, 1, 8, 30, tzinfo=UTC)


class TestGhWorkTracker:
    @pytest.fixture
    def hub(self, tmp_path: Path) -> FakeHub:
        return FakeHub(directory=tmp_path.joinpath('hub')).install()

    @pytest.fixture
    def tracker(self, tmp_path: Path, hub: FakeHub) -> GhWorkTracker:
        issues = GhIssueTracker(root=tmp_path, program=str(hub.program), pull_fields=PULL_FIELDS)
        return GhWorkTracker(issues=issues)

    def test_it_is_a_work_tracker(self, tracker: GhWorkTracker) -> None:
        assert isinstance(tracker, WorkTracker)

    def test_a_pull_request_carries_its_times_and_its_commits(
        self, hub: FakeHub, tracker: GhWorkTracker
    ) -> None:
        opened = Pull(branch=BRANCH, base='main', state='OPEN', merged_at=None, is_draft=True)
        hub.add_pull(opened.replace_with(commits=(COMMIT,)))

        (pull,) = tracker.list_pulls(BRANCH)

        assert pull.is_open_draft
        assert pull.created_at == datetime(2026, 12, 1, 9, tzinfo=UTC)
        assert [(commit.oid, commit.authored_date) for commit in pull.commits] == [
            ('a1', AUTHORED_AT)
        ]
        assert name_committed_tasks(map(create_pulled_commit, pull.commits)) == {'T1', 'T2'}

    def test_a_pull_request_says_when_it_was_closed_and_what_it_was_merged_as(
        self, hub: FakeHub, tracker: GhWorkTracker
    ) -> None:
        hub.add_pull(Pull(branch=BRANCH, base='main', merge='c3'))

        (pull,) = tracker.list_pulls(BRANCH)

        assert pull.closed_at == pull.merged_at == datetime(2026, 12, 1, 10, tzinfo=UTC)
        assert pull.merge_commit == MergeCommit(oid='c3')

    def test_every_pushed_branch_is_listed_by_its_name(
        self, hub: FakeHub, tracker: GhWorkTracker
    ) -> None:
        hub.push(BRANCH, COMMIT)
        hub.push('docs')

        assert tracker.list_branches() == {BRANCH, 'docs'}

    def test_the_commits_of_a_branch_with_a_slash_are_read(
        self, hub: FakeHub, tracker: GhWorkTracker
    ) -> None:
        hub.push(BRANCH, COMMIT)

        (commit,) = tracker.list_commits('main', BRANCH)

        assert (commit.sha, commit.message, commit.authored_at) == (
            'a1',
            COMMIT.message,
            AUTHORED_AT,
        )

    def test_a_comparison_gh_refuses_is_an_error(self, tracker: GhWorkTracker) -> None:
        with pytest.raises(GhFailedError):
            tracker.list_commits('main', 'gone')
