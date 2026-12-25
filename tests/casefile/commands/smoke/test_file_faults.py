"""A file the system refuses is one line on standard error, and never a traceback."""

from typing import TYPE_CHECKING

import pytest
from red_thread_casefile.domain import PROGRAM

if TYPE_CHECKING:
    from pathlib import Path

    from tests.casefile.commands.cli import CliHarness, CliRun


class TestFileFaults:
    @pytest.fixture
    def exclude(self, cli: CliHarness) -> Path:
        path = cli.git.root.joinpath('.git', 'info', 'exclude')
        path.unlink(missing_ok=True)
        path.mkdir(parents=True)
        return path

    def run_init(self, cli: CliHarness) -> CliRun:
        framing = ('--target', 'retry stall', '--kind', 'claim', '--bar', 'name the line')
        return cli.run('init', '--root', str(cli.git.root), *framing)

    def assert_refused_in_one_line(self, result: CliRun, path: Path) -> None:
        assert (result.code, result.out) == (1, '')
        assert result.err.startswith(f'{PROGRAM}: {path}')
        assert result.err.count('\n') == 1

    def test_a_case_that_cannot_be_written_is_refused(self, cli: CliHarness) -> None:
        cli.git.write('.red-thread', 'a file')

        result = self.run_init(cli)

        self.assert_refused_in_one_line(result, cli.git.root.joinpath('.red-thread'))
        assert 'cannot be written: ' in result.err

    def test_a_thread_that_cannot_be_read_is_refused(self, cli: CliHarness, case: Path) -> None:
        thread = case.joinpath('threads', 'T1.md')
        thread.mkdir()

        result = cli.check(case)

        self.assert_refused_in_one_line(result, thread)
        assert 'cannot be read: ' in result.err

    def test_a_page_that_is_a_link_is_refused(self, cli: CliHarness, case: Path) -> None:
        outside = cli.git.root.parent.joinpath('outside.html')
        outside.write_text('precious', encoding='utf-8')
        case.joinpath('board.html').symlink_to(outside)

        result = cli.render(case, '--html')

        assert result.code == 1
        assert result.err.startswith(f'{PROGRAM}: {case.joinpath("board.html")} is not written')
        assert outside.read_text(encoding='utf-8') == 'precious'

    def test_init_succeeds_without_the_exclude_line_and_says_so(
        self, cli: CliHarness, exclude: Path
    ) -> None:
        result = self.run_init(cli)

        assert result.code == 0
        assert result.out.startswith('created ')
        assert result.err.startswith(f'{exclude} cannot be written: ')
        assert '.red-thread/ as untracked' in result.err
        assert result.err.count('\n') == 1
