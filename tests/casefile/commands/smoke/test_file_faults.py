"""A file the system refuses is one line on standard error, and never a traceback."""

import os
from typing import TYPE_CHECKING

import pytest
from red_thread_casefile.domain import PROGRAM

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from tests.casefile.commands.cli import CliHarness, CliRun


def assert_refused_in_one_line(result: CliRun, path: Path, access: str) -> None:
    assert (result.code, result.out) == (1, '')
    assert result.err.startswith(f'{PROGRAM}: {path}')
    assert f' cannot be {access}: ' in result.err
    assert result.err.count('\n') == 1


class TestInitFaults:
    @pytest.fixture
    def exclude(self, cli: CliHarness) -> Path:
        path = cli.git.root.joinpath('.git', 'info', 'exclude')
        path.unlink(missing_ok=True)
        path.mkdir(parents=True)
        return path

    @pytest.fixture
    def state_file(self, cli: CliHarness) -> Path:
        cli.git.write('.red-thread', 'a file')
        return cli.git.root.joinpath('.red-thread')

    def run_init(self, cli: CliHarness) -> CliRun:
        framing = ('--target', 'retry stall', '--kind', 'claim', '--bar', 'name the line')
        return cli.run('init', '--root', str(cli.git.root), *framing)

    def test_a_case_that_cannot_be_written_is_refused(
        self, cli: CliHarness, state_file: Path
    ) -> None:
        assert_refused_in_one_line(self.run_init(cli), state_file, 'written')

    def test_init_succeeds_without_the_exclude_line_and_says_so(
        self, cli: CliHarness, exclude: Path
    ) -> None:
        result = self.run_init(cli)

        assert result.code == 0
        assert result.out.startswith('created ')
        assert result.err.startswith(f'{exclude} cannot be written: ')
        assert result.err.endswith(
            ".red-thread/ was not added to git's exclude file, so keep it out of commits.\n"
        )
        assert result.err.count('\n') == 1


class TestThreadFaults:
    @pytest.fixture
    def thread_directory(self, case: Path) -> Path:
        thread = case.joinpath('threads', 'T1.md')
        thread.mkdir()
        return thread

    @pytest.fixture
    def closed_threads(self, case: Path) -> Iterator[Path]:
        threads = case.joinpath('threads')
        threads.joinpath('T1.md').write_text('not a thread\n', encoding='utf-8')
        threads.chmod(0o000)
        if os.access(threads, os.R_OK):
            threads.chmod(0o755)
            pytest.skip('the user reads directories whatever their mode')
        yield threads
        threads.chmod(0o755)

    def test_a_thread_that_cannot_be_read_is_refused(
        self, cli: CliHarness, case: Path, thread_directory: Path
    ) -> None:
        assert_refused_in_one_line(cli.check(case), thread_directory, 'read')

    def test_a_threads_directory_that_cannot_be_read_is_refused(
        self, cli: CliHarness, case: Path, closed_threads: Path
    ) -> None:
        assert_refused_in_one_line(cli.check(case), closed_threads, 'read')


class TestLinkedBoard:
    @pytest.fixture
    def precious(self, cli: CliHarness) -> Path:
        outside = cli.git.root.parent.joinpath('outside.html')
        outside.write_text('precious', encoding='utf-8')
        return outside

    @pytest.fixture
    def linked_board(self, case: Path, precious: Path) -> Path:
        link = case.joinpath('board.html')
        link.symlink_to(precious)
        return link

    def test_a_page_that_is_a_link_is_refused(
        self, cli: CliHarness, linked_board: Path, precious: Path
    ) -> None:
        result = cli.render(linked_board.parent, '--html')

        assert result.code == 1
        assert result.err.startswith(f'{PROGRAM}: {linked_board} is not written')
        assert precious.read_text(encoding='utf-8') == 'precious'
