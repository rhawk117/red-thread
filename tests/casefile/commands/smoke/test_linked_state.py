"""A case reached through a link belongs to the repository of the .red-thread the path names."""

from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.casefile.commands.cli import read_case
from tests.casefile.ledger.builders import KNOWN

if TYPE_CHECKING:
    from tests.casefile.commands.cli import CliHarness


class TestLinkedState:
    @pytest.fixture
    def elsewhere(self, cli: CliHarness) -> Path:
        directory = cli.git.root.parent.joinpath('notes', 'state')
        directory.mkdir(parents=True)
        return directory

    @pytest.fixture
    def linked(self, cli: CliHarness, elsewhere: Path) -> CliHarness:
        link = cli.git.root.joinpath('.red-thread')
        link.symlink_to(elsewhere, target_is_directory=True)
        return cli

    @pytest.fixture
    def printed(self, linked: CliHarness) -> Path:
        framing = ('--target', 'retry stall', '--kind', 'claim', '--bar', 'name the line')
        result = linked.run('init', '--root', str(linked.git.root), *framing)
        return Path(result.out.splitlines()[0].removeprefix('created '))

    @pytest.fixture
    def cited(self, linked: CliHarness, printed: Path) -> Path:
        linked.write(printed, KNOWN)
        return printed

    def test_init_prints_the_case_under_the_repository_and_records_its_head(
        self, linked: CliHarness, printed: Path
    ) -> None:
        case = read_case(printed)

        assert printed.parent == linked.git.root.joinpath('.red-thread')
        assert case is not None
        assert case.head == linked.git.head

    @pytest.mark.usefixtures('printed')
    def test_init_keeps_the_link_out_of_git(self, linked: CliHarness) -> None:
        assert linked.git.run('status', '--porcelain') == ''

    def test_check_reads_a_citation_from_the_repository(
        self, linked: CliHarness, cited: Path
    ) -> None:
        assert linked.check(cited).code == 0

    def test_a_path_that_names_no_red_thread_is_refused(
        self, linked: CliHarness, cited: Path, elsewhere: Path
    ) -> None:
        behind = elsewhere.joinpath(cited.name)

        result = linked.check(behind)

        assert (result.code, result.out) == (1, '')
        assert f'{behind} is not in a .red-thread directory' in result.err


class TestLinkToACase:
    @pytest.fixture
    def current(self, cli: CliHarness, case: Path) -> Path:
        cli.write(case, KNOWN)
        link = cli.git.root.parent.joinpath('current-case')
        link.symlink_to(case, target_is_directory=True)
        return link

    def test_check_reads_a_citation_from_the_repository(
        self, cli: CliHarness, current: Path
    ) -> None:
        result = cli.check(current)

        assert (result.code, result.err) == (0, '')
        assert '1 ok' in result.out

    def test_the_board_is_written_in_the_case(
        self, cli: CliHarness, case: Path, current: Path
    ) -> None:
        result = cli.render(current, '--html')

        assert result.out.endswith(f'wrote {case.joinpath("board.html")}\n'), result.err
