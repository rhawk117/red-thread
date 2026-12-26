"""casefile init, driven through main(argv) against a temporary git repository."""

import re
from typing import TYPE_CHECKING

from red_thread_casefile.domain import CASE_FILE, PROGRAM

from tests.casefile.commands.cli import read_case

if TYPE_CHECKING:
    from tests.casefile.commands.cli import CliHarness

CASE_DIRECTORY = re.compile(r'created .*/\.red-thread/\d{8}-why-does-the-retry-queue\n')


class TestInit:
    def test_init_creates_the_case_and_reports_what_the_repository_offers(
        self, cli: CliHarness
    ) -> None:
        result = cli.run(
            'init',
            '--root',
            str(cli.git.root),
            '--target',
            'Why does the retry queue stall under load',
            '--kind',
            'root-cause',
            '--bar',
            'name the line',
        )

        assert result.code == 0
        assert result.err == ''
        assert CASE_DIRECTORY.match(result.out)
        assert 'languages: Python' in result.out
        assert 'navigation tool' not in result.out.lower()

    def test_init_writes_a_case_file_that_records_the_framing_and_the_head(
        self, cli: CliHarness
    ) -> None:
        case = cli.init('retry stall', '--publish')

        record = read_case(case)
        assert record is not None
        assert (record.target, record.kind, record.bar) == (
            'retry stall',
            'root-cause',
            'name the line',
        )
        assert record.publish is True
        assert record.head == cli.git.head

    def test_init_writes_the_title_and_round_zero_under_the_frontmatter(
        self, cli: CliHarness
    ) -> None:
        case = cli.init('retry stall')

        lines = case.joinpath(CASE_FILE).read_text(encoding='utf-8').splitlines()

        assert lines[0] == '---'
        assert '# retry stall' in lines
        assert lines[-1].startswith('## Round 0 · ')
        assert lines[-1].endswith(f' · {cli.git.head[:7]}')
        assert case.joinpath('threads').is_dir()

    def test_slug_names_the_case_instead_of_the_target(self, cli: CliHarness) -> None:
        case = cli.init('a long target that is not used', '--slug', 'Cache miss storm')

        assert re.fullmatch(r'\d{8}-cache-miss-storm', case.name)

    def test_a_secret_in_the_target_does_not_name_the_case(self, cli: CliHarness) -> None:
        case = cli.init('AKIAIOSFODNN7EXAMPLE is in the log')

        assert re.fullmatch(r'\d{8}-redacted-aws-access-key-is', case.name)

    def test_init_keeps_the_case_out_of_git(self, cli: CliHarness) -> None:
        cli.init()

        assert '.red-thread/' in cli.git.root.joinpath('.git', 'info', 'exclude').read_text(
            encoding='utf-8'
        )
        assert cli.git.run('status', '--porcelain') == ''

    def test_a_second_init_of_the_same_case_is_refused(self, cli: CliHarness) -> None:
        case = cli.init()
        before = case.joinpath(CASE_FILE).read_bytes()

        result = cli.run(
            'init',
            '--root',
            str(cli.git.root),
            '--target',
            'why the retry queue stalls',
            '--kind',
            'claim',
            '--bar',
            'a different bar',
        )

        assert result.code == 1
        assert result.out == ''
        assert result.err.startswith(f'{PROGRAM}: ')
        assert 'already exists' in result.err
        assert case.joinpath(CASE_FILE).read_bytes() == before

    def test_repeated_inits_exclude_the_directory_from_git_once(self, cli: CliHarness) -> None:
        cli.init('first case')
        cli.init('second case')
        cli.init('third case')

        lines = cli.git.root.joinpath('.git', 'info', 'exclude').read_text(encoding='utf-8')
        assert lines.splitlines().count('.red-thread/') == 1
