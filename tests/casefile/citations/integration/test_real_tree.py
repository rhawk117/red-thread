"""Citations against real files: reading, resolving, and the files that must stay unread."""

from typing import TYPE_CHECKING

import pytest
from red_thread_casefile.errors import OutsideCitationError, UnresolvedCitationError
from red_thread_core.store import GitSourceTree

from tests.casefile.citations.cases import SLEEP_CITE, SLEEP_LINE
from tests.casefile.ledger.builders import QUEUE_LINES, QUEUE_PATH, create_valid_finding

if TYPE_CHECKING:
    from red_thread_casefile.domain import CaseFinding

    from tests.casefile.ledger.directory import DirectoryHarness
    from tests.casefile.ledger.git_repository import GitRepository

OUTSIDE_TEXT = 'text of a file outside the repository'


def leaving_path_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('path', ['notes.md', 'docs/notes.md'])


def staying_path_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('path', [QUEUE_PATH, 'queue.py', 'src/gone.py', 'a\0b.py'])


class TestGitSourceTreeReads:
    def test_file_is_read_as_its_lines(self, git_repository: GitRepository) -> None:
        assert git_repository.tree.read_lines(QUEUE_PATH) == QUEUE_LINES

    def test_missing_file_has_no_lines(self, git_repository: GitRepository) -> None:
        assert git_repository.tree.read_lines('src/gone.py') is None

    def test_directory_has_no_lines(self, git_repository: GitRepository) -> None:
        assert git_repository.tree.read_lines('src') is None

    def test_file_that_is_not_text_is_read_without_failing(
        self, git_repository: GitRepository
    ) -> None:
        git_repository.root.joinpath('blob.bin').write_bytes(b'ok\n\xff\xfe\nend\n')

        lines = git_repository.tree.read_lines('blob.bin')

        assert lines is not None
        assert (lines[0], lines[2]) == ('ok', 'end')


class TestLinkedFiles:
    @pytest.fixture
    def linked(self, git_repository: GitRepository) -> GitRepository:
        outside = git_repository.root.parent.joinpath('outside')
        outside.mkdir()
        outside.joinpath('notes.md').write_text(f'{OUTSIDE_TEXT}\n', encoding='utf-8')
        root = git_repository.root
        root.joinpath('notes.md').symlink_to(outside.joinpath('notes.md'))
        root.joinpath('docs').symlink_to(outside, target_is_directory=True)
        root.joinpath('queue.py').symlink_to(root.joinpath(QUEUE_PATH))
        return git_repository

    @pytest.fixture
    def tree_behind_a_link(self, git_repository: GitRepository) -> GitSourceTree:
        link = git_repository.root.parent.joinpath('link')
        link.symlink_to(git_repository.root, target_is_directory=True)
        return GitSourceTree(root=link)

    @leaving_path_cases()
    def test_a_link_that_leaves_the_repository_is_outside_and_has_no_lines(
        self, linked: GitRepository, path: str
    ) -> None:
        assert linked.tree.is_outside(path)
        assert linked.tree.read_lines(path) is None

    @staying_path_cases()
    def test_every_other_path_is_not_outside(self, linked: GitRepository, path: str) -> None:
        assert not linked.tree.is_outside(path)

    def test_a_link_inside_the_repository_is_followed(self, linked: GitRepository) -> None:
        assert linked.tree.read_lines('queue.py') == QUEUE_LINES

    def test_a_repository_reached_through_a_link_is_read(
        self, tree_behind_a_link: GitSourceTree
    ) -> None:
        assert tree_behind_a_link.read_lines(QUEUE_PATH) == QUEUE_LINES


class TestLineNumbering:
    def test_lines_are_numbered_the_way_an_editor_numbers_them(
        self, git_repository: GitRepository
    ) -> None:
        separators = f'a{chr(0x0C)}b{chr(0x85)}c{chr(0x2028)}d'
        git_repository.root.joinpath('odd.txt').write_text(
            f'{separators}\nsecond\n', encoding='utf-8'
        )

        assert git_repository.tree.read_lines('odd.txt') == (separators, 'second')


class TestCitationsAgainstRealFiles:
    @pytest.fixture
    def harness(self, framed_directory_harness: DirectoryHarness) -> DirectoryHarness:
        return framed_directory_harness

    @pytest.fixture
    def leaving(self, harness: DirectoryHarness) -> DirectoryHarness:
        outside = harness.git.root.parent.joinpath('outside.txt')
        outside.write_text(f'{OUTSIDE_TEXT}\n', encoding='utf-8')
        harness.git.root.joinpath('notes.txt').symlink_to(outside)
        harness.seed(None, self.create_cited(harness, 'notes.txt:1', None))
        return harness

    def create_cited(
        self, harness: DirectoryHarness, citation: str, quote: str | None
    ) -> CaseFinding:
        head = harness.casefile.tree.get_head()
        return create_valid_finding('known').replace_with(citation=citation, quote=quote, head=head)

    def citation_line_three(self, harness: DirectoryHarness) -> None:
        harness.seed(None, self.create_cited(harness, SLEEP_CITE, SLEEP_LINE))

    def test_a_quoted_citation_checks_ok_against_the_file(self, harness: DirectoryHarness) -> None:
        self.citation_line_three(harness)

        checked = harness.check()

        assert checked.problems == ()
        assert [citation_check.state for citation_check in checked.citation_checks] == ['ok']

    def test_check_follows_the_file_as_it_is_edited(self, harness: DirectoryHarness) -> None:
        self.citation_line_three(harness)
        queue = harness.git.root.joinpath(QUEUE_PATH)

        queue.write_text('# a new header\n' + queue.read_text(encoding='utf-8'), encoding='utf-8')
        [moved] = harness.check().citation_checks
        queue.write_text('import time\ndef retry(job):\n    pass\n', encoding='utf-8')
        [changed] = harness.check().citation_checks
        queue.unlink()
        [missing] = harness.check().citation_checks

        assert (moved.state, moved.moved_to) == ('moved', 4)
        assert changed.state == 'changed'
        assert missing.state == 'missing'

    def test_a_citation_of_a_line_past_the_end_of_the_real_file_is_unresolved(
        self, harness: DirectoryHarness
    ) -> None:
        past_end = f'{QUEUE_PATH}:{len(QUEUE_LINES) + 1}'
        harness.seed(None, self.create_cited(harness, past_end, None))

        [problem] = harness.check().problems

        assert isinstance(problem, UnresolvedCitationError)

    def test_a_citation_that_leaves_through_a_link_says_so_and_its_text_is_not_shown(
        self, leaving: DirectoryHarness
    ) -> None:
        [problem] = leaving.check().problems

        assert isinstance(problem, OutsideCitationError)
        assert 'notes.txt:1 is not read, because it leaves the repository' in str(problem)
        assert OUTSIDE_TEXT not in str(problem)

    @pytest.mark.parametrize('style', ['parent', 'absolute'])
    def test_a_file_outside_the_repository_is_never_read(
        self, harness: DirectoryHarness, style: str
    ) -> None:
        outside = harness.git.root.parent.joinpath('outside.txt')
        outside.write_text(f'{OUTSIDE_TEXT}\n', encoding='utf-8')
        citation = f'../{outside.name}:1' if style == 'parent' else f'{outside}:1'
        harness.seed(None, self.create_cited(harness, citation, None))

        checked = harness.check()

        assert [citation_check.state for citation_check in checked.citation_checks] == ['unchecked']
        assert not any(OUTSIDE_TEXT in str(problem) for problem in checked.problems)
