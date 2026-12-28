"""Framing a case in a real git repository: its head, its languages and its exclusion."""

import os
from typing import TYPE_CHECKING

import pytest
from red_thread_casefile.packaged import load_wording
from red_thread_casefile.services import EXCLUDED, CaseFile, Framing
from red_thread_casefile.store import DirectoryCaseRepository
from red_thread_core.store import GitSourceTree

from tests.casefile.ledger.directory import create_directory_harness
from tests.codec import YAML
from tests.core.timekeeping.clock import FixedClock

if TYPE_CHECKING:
    from pathlib import Path

    from tests.casefile.ledger.directory import DirectoryHarness
    from tests.casefile.ledger.git_repository import GitRepository

FRAMING = Framing(
    id='20261121-retry-queue-slowdown',
    target='why the retry queue stalls',
    kind='root-cause',
    bar='name the line that stalls it',
)


def read_exclusions(git: GitRepository) -> list[str]:
    path = git.root.joinpath('.git', 'info', 'exclude')
    return path.read_text(encoding='utf-8').splitlines() if path.is_file() else []


class TestFrameInGit:
    def test_case_is_recorded_with_the_real_head_and_the_languages_of_tracked_files(
        self, directory_harness: DirectoryHarness
    ) -> None:
        directory_harness.git.write('untracked.rs', 'fn main() {}\n')

        case = directory_harness.casefile.frame(FRAMING)

        assert case.head == directory_harness.git.head
        assert case.capabilities.languages == ('Python',)
        assert directory_harness.casefile.read().case == case

    def test_case_framed_before_the_first_commit_has_no_head(
        self, empty_repository: GitRepository
    ) -> None:
        harness = create_directory_harness(empty_repository)

        case = harness.casefile.frame(FRAMING)

        assert case.head is None
        assert case.capabilities.languages == ()

    def test_case_directory_is_untracked_and_hidden_from_git_status(
        self, directory_harness: DirectoryHarness
    ) -> None:
        directory_harness.casefile.frame(FRAMING)

        assert directory_harness.git.run('status', '--porcelain') == ''


class TestListFiles:
    def test_a_name_that_is_not_ascii_is_listed_as_it_is(
        self, git_repository: GitRepository
    ) -> None:
        git_repository.write('src/日本/queue.py', 'CAP = 5\n')
        git_repository.commit('add a queue')

        assert 'src/日本/queue.py' in git_repository.tree.list_files()

    def test_a_name_that_is_not_utf_8_does_not_stop_the_listing(
        self, git_repository: GitRepository
    ) -> None:
        name = os.fsdecode(b'caf\xe9.py')
        git_repository.write(name, 'CAP = 5\n')
        git_repository.commit('add a queue')

        assert name in git_repository.tree.list_files()


class TestWithoutGit:
    @pytest.fixture
    def tree(self, git_repository: GitRepository, monkeypatch: pytest.MonkeyPatch) -> GitSourceTree:
        monkeypatch.setenv('PATH', str(git_repository.root.joinpath('no-tools')))
        return git_repository.tree

    def test_tree_has_no_head_and_no_files_when_git_is_not_installed(
        self, tree: GitSourceTree
    ) -> None:
        assert tree.get_head() is None
        assert tree.list_files() == ()


class TestExclusion:
    @pytest.fixture
    def linked(self, git_repository: GitRepository) -> GitRepository:
        elsewhere = git_repository.root.parent.joinpath('elsewhere')
        elsewhere.mkdir()
        link = git_repository.root.joinpath('.red-thread')
        link.symlink_to(elsewhere, target_is_directory=True)
        return git_repository

    @pytest.fixture
    def latin_exclude(self, git_repository: GitRepository) -> Path:
        exclude = git_repository.root.joinpath('.git', 'info', 'exclude')
        exclude.write_bytes(b'# caf\xe9\n')
        return exclude

    def test_excluded_once_however_often_it_is_asked(self, git_repository: GitRepository) -> None:
        tree = git_repository.tree

        tree.exclude(EXCLUDED)
        tree.exclude(EXCLUDED)
        tree.exclude(EXCLUDED)

        assert read_exclusions(git_repository).count(EXCLUDED) == 1

    def test_excluded_once_across_several_cases_in_one_repository(
        self, directory_harness: DirectoryHarness
    ) -> None:
        directory_harness.casefile.frame(FRAMING)
        second_directory = directory_harness.git.root.joinpath('.red-thread', 'second-case')
        second = CaseFile(
            repository=DirectoryCaseRepository(directory=second_directory),
            tree=GitSourceTree(root=directory_harness.git.root),
            clock=FixedClock(),
            wording=load_wording(),
            codec=YAML,
        )

        second.frame(FRAMING)

        assert read_exclusions(directory_harness.git).count(EXCLUDED) == 1

    def test_existing_exclusions_are_kept(self, git_repository: GitRepository) -> None:
        exclude = git_repository.root.joinpath('.git', 'info', 'exclude')
        exclude.parent.mkdir(parents=True, exist_ok=True)
        exclude.write_text('# mine\nbuild/\n', encoding='utf-8')

        git_repository.tree.exclude(EXCLUDED)

        assert read_exclusions(git_repository)[-3:] == ['# mine', 'build/', EXCLUDED][-3:]
        assert 'build/' in read_exclusions(git_repository)

    def test_exclusion_is_its_own_line_when_the_file_has_no_final_newline(
        self, git_repository: GitRepository
    ) -> None:
        exclude = git_repository.root.joinpath('.git', 'info', 'exclude')
        exclude.parent.mkdir(parents=True, exist_ok=True)
        exclude.write_text('build/', encoding='utf-8')

        git_repository.tree.exclude(EXCLUDED)

        assert read_exclusions(git_repository) == ['build/', EXCLUDED]

    def test_a_linked_directory_is_hidden_from_git_status(self, linked: GitRepository) -> None:
        linked.tree.exclude(EXCLUDED)

        assert linked.run('status', '--porcelain') == ''

    def test_an_exclude_file_that_is_not_utf_8_is_extended(
        self, git_repository: GitRepository, latin_exclude: Path
    ) -> None:
        git_repository.tree.exclude(EXCLUDED)

        assert latin_exclude.read_bytes() == b'# caf\xe9\n.red-thread/\n'

    def test_directory_outside_any_repository_is_left_alone(self, tmp_path: Path) -> None:
        plain = tmp_path.joinpath('plain')
        plain.mkdir()
        tree = GitSourceTree(root=plain)

        tree.exclude(EXCLUDED)

        assert list(plain.iterdir()) == []
        assert tree.get_head() is None
        assert tree.list_files() == ()
