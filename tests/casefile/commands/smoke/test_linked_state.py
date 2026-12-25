"""A case in a .red-thread that is a link to a directory elsewhere belongs to the repository."""

from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.casefile.commands.cli import read_case
from tests.casefile.ledger.builders import KNOWN

if TYPE_CHECKING:
    from tests.casefile.commands.cli import CliHarness


class TestLinkedState:
    @pytest.fixture
    def linked(self, cli: CliHarness) -> CliHarness:
        elsewhere = cli.git.root.parent.joinpath('notes', 'state')
        elsewhere.mkdir(parents=True)
        link = cli.git.root.joinpath('.red-thread')
        link.symlink_to(elsewhere, target_is_directory=True)
        return cli

    @pytest.fixture
    def printed(self, linked: CliHarness) -> Path:
        framing = ('--target', 'retry stall', '--kind', 'claim', '--bar', 'name the line')
        result = linked.run('init', '--root', str(linked.git.root), *framing)
        return Path(result.out.splitlines()[0].removeprefix('created '))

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
        self, linked: CliHarness, printed: Path
    ) -> None:
        linked.write(printed, KNOWN)

        assert linked.check(printed).code == 0
