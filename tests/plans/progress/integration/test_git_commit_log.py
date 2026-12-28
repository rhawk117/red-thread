"""GitCommitLog: the commits a local branch has and its base has not, from a real repository."""

from typing import TYPE_CHECKING

import pytest
from red_thread_plans.progress.store import CommitLog, GitCommitLog

if TYPE_CHECKING:
    from tests.casefile.ledger.git_repository import GitRepository

BASE = 'main'
BRANCH = 'cap-attempts'
MESSAGE = 'feat: count (T1)\n\nOne line\nand another.'


def remote_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('remote', ['origin', 'upstream'])


class TestGitCommitLog:
    @pytest.fixture
    def branched(self, git_repository: GitRepository) -> GitRepository:
        git_repository.run('branch', '--move', BASE)
        git_repository.run('checkout', '--quiet', '-b', BRANCH)
        return git_repository

    @pytest.fixture
    def log(self, branched: GitRepository) -> GitCommitLog:
        return GitCommitLog(git=branched.tree)

    def commit(self, repository: GitRepository, message: str) -> str:
        repository.write('notes.txt', message)
        return repository.commit(message).strip()

    def test_it_is_a_commit_log(self, log: GitCommitLog) -> None:
        assert isinstance(log, CommitLog)

    def test_a_branch_lists_its_own_commits_with_their_whole_messages(
        self, branched: GitRepository, log: GitCommitLog
    ) -> None:
        first = self.commit(branched, MESSAGE)
        second = self.commit(branched, 'fix: stop at the cap')

        newest, oldest = log.list_commits(BASE, BRANCH)

        assert (newest.sha, oldest.sha) == (second, first)
        assert oldest.message.strip() == MESSAGE
        assert oldest.authored_at.tzinfo is not None

    def test_a_branch_without_a_commit_of_its_own_lists_none(self, log: GitCommitLog) -> None:
        assert log.list_commits(BASE, BRANCH) == ()

    def test_a_branch_that_is_not_here_lists_none(self, log: GitCommitLog) -> None:
        assert log.list_commits(BASE, 'elsewhere') == ()

    @remote_cases()
    def test_what_a_remote_base_already_has_is_left_out(
        self, branched: GitRepository, log: GitCommitLog, remote: str
    ) -> None:
        landed = self.commit(branched, 'feat: landed already')
        branched.run('remote', 'add', remote, str(branched.root))
        branched.run('update-ref', f'refs/remotes/{remote}/{BASE}', landed)
        own = self.commit(branched, 'feat: not landed yet')

        assert [commit.sha for commit in log.list_commits(BASE, BRANCH)] == [own]

    def test_a_pushed_branch_whose_name_ends_in_that_of_the_base_keeps_its_commits(
        self, branched: GitRepository, log: GitCommitLog
    ) -> None:
        branch = f'feat/{BASE}'
        branched.run('checkout', '--quiet', '-b', branch)
        own = self.commit(branched, 'feat: count')
        branched.run('remote', 'add', 'origin', str(branched.root))
        branched.run('update-ref', f'refs/remotes/origin/{branch}', own)

        assert [commit.sha for commit in log.list_commits(BASE, branch)] == [own]
