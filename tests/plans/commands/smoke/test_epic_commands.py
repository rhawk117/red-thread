"""redthread-epic init and check, driven through run_app in a git repository."""

import re
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.domain import PLAN_FILE

from tests.casefile.launcher.launcher import list_tree, snapshot
from tests.params import as_labelled_params
from tests.plans.commands.records import BOTTOM, TOP, edit_record
from tests.plans.epics.builders import BASE, TITLE

if TYPE_CHECKING:
    from pathlib import Path

    from tests.plans.commands.cli import EpicHarness
    from tests.plans.commands.records import StackedEpic

UNKNOWN_CASE = '20261126-no-such-case'


def plan_name_escape_cases() -> pytest.MarkDecorator:
    names = {'parent': '..', 'directory-itself': '.', 'empty': "''"}
    return pytest.mark.parametrize(
        'written', [pytest.param(written, id=name) for name, written in names.items()]
    )


def swallowed_option_cases() -> pytest.MarkDecorator:
    options = ('--base', '--case', '--root', '--slug', '--title', '--base=main')
    return pytest.mark.parametrize('option', as_labelled_params({name: name for name in options}))


class TestInit:
    @pytest.fixture
    def epic(self, epics: EpicHarness, grounded: Path) -> Path:
        return epics.open(grounded.name)

    def assert_refused_without_a_file(
        self, epics: EpicHarness, code: int, reason: str, *arguments: str
    ) -> None:
        before = list_tree(epics.root)
        result = epics.run('init', '--root', str(epics.root), '--title', TITLE, *arguments)
        assert (result.code, result.out) == (code, '')
        assert reason in result.err
        assert list_tree(epics.root) == before

    def test_the_epic_sits_under_epics_with_its_base_and_its_case_as_c1(
        self, epics: EpicHarness, grounded: Path, epic: Path
    ) -> None:
        text = epic.read_text(encoding='utf-8')

        assert epic.parent.parent == epics.root.joinpath('.red-thread', 'epics').resolve()
        assert epic.name == 'epic.md'
        assert text.startswith(f'---\nid: {epic.parent.name}\ntitle: {TITLE}\nstatus: draft\n')
        assert f'\nbase: {BASE}\ncases:\n  C1: {grounded.name}\n' in text

    def test_an_epic_with_no_base_is_a_usage_error(
        self, epics: EpicHarness, grounded: Path
    ) -> None:
        self.assert_refused_without_a_file(epics, 2, '--base', '--case', grounded.name)

    def test_an_epic_with_no_case_is_refused(self, epics: EpicHarness) -> None:
        self.assert_refused_without_a_file(epics, 1, 'no case is named', '--base', BASE)

    def test_an_epic_on_an_unknown_case_is_refused(
        self, epics: EpicHarness, grounded: Path
    ) -> None:
        cases = ('--case', grounded.name, '--case', UNKNOWN_CASE)
        reason = f'case {UNKNOWN_CASE} is not under {grounded.resolve().parent}/'
        self.assert_refused_without_a_file(epics, 1, reason, '--base', BASE, *cases)

    @pytest.mark.usefixtures('epic')
    def test_a_second_epic_with_the_same_id_is_refused(
        self, epics: EpicHarness, grounded: Path
    ) -> None:
        self.assert_refused_without_a_file(
            epics, 1, 'already exists', '--base', BASE, '--case', grounded.name
        )


class TestTitle:
    @swallowed_option_cases()
    def test_an_option_in_the_place_of_the_title_is_refused_and_nothing_written(
        self, epics: EpicHarness, grounded: Path, option: str
    ) -> None:
        before = list_tree(epics.root)

        result = epics.init(grounded.name, title=option)

        assert (result.code, result.out) == (1, '')
        assert f'--title has no text, so {option!r} was read as the title' in result.err
        assert list_tree(epics.root) == before

    def test_a_title_may_start_with_a_dash(self, epics: EpicHarness, grounded: Path) -> None:
        title = '--dry-run for the retry command'

        epic = epics.open(grounded.name, title=title)

        assert f'title: {title}\n' in epic.read_text(encoding='utf-8')

    def test_a_secret_in_the_title_does_not_name_the_epic(
        self, epics: EpicHarness, grounded: Path
    ) -> None:
        epic = epics.open(grounded.name, title='Rotate password=hunter2hunter2 at login')

        assert re.fullmatch(r'\d{8}-rotate-password-redacted-[a-z]+-[a-z]+', epic.parent.name)


class TestCheck:
    def test_a_sound_epic_prints_its_stack_from_the_bottom_whatever_the_file_order(
        self, epics: EpicHarness, stacked: StackedEpic
    ) -> None:
        text = stacked.epic.read_text(encoding='utf-8')

        result = epics.check(stacked.epic)

        assert text.index(f'### {TOP}') < text.index(f'### {BOTTOM}')
        assert result.code == 0, result.err
        assert result.out.startswith(f'checked {stacked.epic}: ')
        assert result.out.endswith(f'\n- queue: {BOTTOM}, then {TOP}\n')

    def test_the_directory_of_an_epic_is_checked_as_its_epic(
        self, epics: EpicHarness, stacked: StackedEpic
    ) -> None:
        assert epics.check(stacked.epic.parent) == epics.check(stacked.epic)

    def test_check_writes_nothing(self, epics: EpicHarness, stacked: StackedEpic) -> None:
        before = snapshot(epics.root)

        epics.check(stacked.epic)

        assert snapshot(epics.root) == before


class TestCheckFaults:
    @pytest.fixture
    def fresh(self, epics: EpicHarness, grounded: Path) -> Path:
        return epics.open(grounded.name)

    @pytest.fixture
    def cyclic(self, stacked: StackedEpic) -> StackedEpic:
        edit_record(stacked.epic, ('after: []', f'after: [{TOP}]'))
        return stacked

    @pytest.fixture
    def misread(self, stacked: StackedEpic) -> StackedEpic:
        edit_record(stacked.bottom, ("lights: 'on'", 'lights: on'))
        return stacked

    @pytest.fixture
    def leaking(self, stacked: StackedEpic) -> StackedEpic:
        leak = 'Sign in with password = hunter2hunter2'
        edit_record(stacked.epic, ('## Intent\n', f'## Intent\n\n{leak}\n'))
        return stacked

    def test_a_secret_the_issue_would_show_is_refused(
        self, epics: EpicHarness, leaking: StackedEpic
    ) -> None:
        result = epics.check(leaking.epic)

        assert (result.code, result.out) == (1, '')
        assert 'reads as a secret' in result.err

    def test_a_fresh_epic_is_told_what_to_write(self, epics: EpicHarness, fresh: Path) -> None:
        result = epics.check(fresh)

        assert (result.code, result.out) == (1, '')
        assert all(
            reason in result.err
            for reason in ('"## Intent" is empty', '"## Tickets" is empty', 'has no ticket')
        )

    def test_tickets_that_wait_for_each_other_are_refused(
        self, epics: EpicHarness, cyclic: StackedEpic
    ) -> None:
        result = epics.check(cyclic.epic)

        assert (result.code, result.out) == (1, '')
        assert 'wait for each other in a cycle' in result.err

    def test_a_plan_that_cannot_be_read_is_named_with_its_ticket_and_its_file(
        self, epics: EpicHarness, misread: StackedEpic
    ) -> None:
        result = epics.check(misread.epic)

        assert (result.code, result.out) == (1, '')
        assert f'ticket {BOTTOM}, {misread.bottom}: ' in result.err
        assert 'write lights: "on" or lights: "off" with the quotes' in result.err

    def test_a_directory_without_an_epic_names_the_file_it_looked_for(
        self, epics: EpicHarness, stacked: StackedEpic
    ) -> None:
        result = epics.check(stacked.bottom.parent)

        assert (result.code, result.out) == (1, '')
        assert f'no file at {stacked.bottom.with_name("epic.md")}' in result.err


class TestCheckedNames:
    @pytest.fixture
    def copied(self, stacked: StackedEpic) -> Path:
        directory = stacked.epic.parent.with_name(f'{stacked.epic.parent.name}-2')
        directory.mkdir()
        return stacked.epic.copy_into(directory)

    @pytest.fixture
    def pathed(self, grounded: Path, stacked: StackedEpic) -> Path:
        edit_record(stacked.epic, (f'C1: {grounded.name}', f'C1: {grounded}/case.md'))
        return stacked.epic

    def test_a_copy_of_an_epic_is_refused_with_the_id_of_its_own_directory(
        self, epics: EpicHarness, copied: Path
    ) -> None:
        result = epics.check(copied)

        assert (result.code, result.out) == (1, '')
        assert f'write id: {copied.parent.name}.' in result.err

    def test_a_case_named_by_its_path_is_refused_with_the_id_to_write(
        self, epics: EpicHarness, grounded: Path, pathed: Path
    ) -> None:
        result = epics.check(pathed)

        assert (result.code, result.out) == (1, '')
        assert f'Give the id alone: {grounded.name}.' in result.err


class TestPlanNames:
    @pytest.fixture
    def escaping(self, stacked: StackedEpic, written: str) -> StackedEpic:
        tickets = stacked.bottom.parent.parent
        for directory in (tickets, tickets.parent):
            directory.joinpath(PLAN_FILE).write_bytes(stacked.bottom.read_bytes())
        edit_record(stacked.epic, (f'plan: {stacked.bottom.parent.name}\n', f'plan: {written}\n'))
        edit_record(stacked.bottom, (f'epic: {stacked.epic.parent.name}', 'epic: null'))
        return stacked

    @plan_name_escape_cases()
    def test_a_plan_outside_the_tickets_directory_is_not_read(
        self, epics: EpicHarness, escaping: StackedEpic
    ) -> None:
        result = epics.check(escaping.epic)

        assert (result.code, result.out) == (1, '')
        assert 'which is not under .red-thread/tickets/' in result.err
