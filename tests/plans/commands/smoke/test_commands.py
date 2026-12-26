"""redthread-plan init and check, driven through main(argv) in a git repository."""

import re
from typing import TYPE_CHECKING

import pytest

from tests.casefile.launcher.launcher import list_tree
from tests.params import as_labelled_params
from tests.plans.commands.records import edit_record, write_plan
from tests.plans.document.builders import (
    CRITERION,
    SOUND_SECTIONS,
    TITLE,
    edit_plan,
    fill_plan,
    find_line_number,
)

if TYPE_CHECKING:
    from pathlib import Path

    from tests.casefile.commands.cli import CliRun
    from tests.plans.commands.cli import PlanHarness


def case_path_cases() -> pytest.MarkDecorator:
    files = {
        'directory': '',
        'case-file': 'case.md',
        'board': 'board.html',
        'thread': 'threads/T1.md',
    }
    return pytest.mark.parametrize('inside', as_labelled_params(files))


def swallowed_option_cases() -> pytest.MarkDecorator:
    options = ('--case', '--root', '--slug', '--title', '--slug=cap-retries')
    return pytest.mark.parametrize('option', as_labelled_params({name: name for name in options}))


@pytest.fixture
def plan(planner: PlanHarness, grounded: Path) -> Path:
    return planner.open(grounded.name)


@pytest.fixture
def written(plan: Path) -> Path:
    plan.write_text(fill_plan(plan.read_text(encoding='utf-8'), SOUND_SECTIONS), 'utf-8')
    return plan


class TestInit:
    def test_the_plan_sits_under_tickets_with_its_case_as_c1(
        self, planner: PlanHarness, grounded: Path, plan: Path
    ) -> None:
        text = plan.read_text(encoding='utf-8')

        assert plan.parent.parent == planner.root.joinpath('.red-thread', 'tickets').resolve()
        assert plan.name == 'plan.md'
        assert text.startswith(f'---\nid: {plan.parent.name}\ntitle: {TITLE}\nstatus: draft\n')
        assert f'  C1: {grounded.name}\n' in text

    @pytest.mark.usefixtures('plan')
    def test_a_second_plan_with_the_same_id_is_refused(
        self, planner: PlanHarness, grounded: Path
    ) -> None:
        result = planner.init(grounded.name)

        assert result.code == 1
        assert 'already exists' in result.err


class TestTitle:
    def test_a_plan_with_a_blank_title_is_refused_and_nothing_written(
        self, planner: PlanHarness, grounded: Path
    ) -> None:
        before = list_tree(planner.root)

        named = ('--title', ' ', '--slug', 'cap-retries', '--case', grounded.name)
        result = planner.run('init', '--root', str(planner.root), *named)

        assert result.code == 1
        assert "title ' ' is blank" in result.err
        assert list_tree(planner.root) == before

    @swallowed_option_cases()
    def test_an_option_in_the_place_of_the_title_is_refused_and_nothing_written(
        self, planner: PlanHarness, grounded: Path, option: str
    ) -> None:
        before = list_tree(planner.root)

        result = planner.run('init', '--root', str(planner.root), '--title', option, grounded.name)

        assert result.code == 1
        assert f'--title has no text, so {option!r} was read as the title' in result.err
        assert list_tree(planner.root) == before

    def test_a_title_may_start_with_a_dash(self, planner: PlanHarness, grounded: Path) -> None:
        title = '--dry-run for the retry command'

        plan = planner.open(grounded.name, title=title)

        assert f'title: {title}\n' in plan.read_text(encoding='utf-8')


class TestSecretInTheTitle:
    title = 'Rotate password=hunter2hunter2 at login'

    @pytest.fixture
    def leaking(self, planner: PlanHarness, grounded: Path) -> Path:
        plan = planner.open(grounded.name, title=self.title)
        write_plan(plan)
        return plan

    def test_it_does_not_name_the_plan(self, leaking: Path) -> None:
        assert re.fullmatch(r'\d{8}-rotate-password-redacted-[a-z]+-[a-z]+', leaking.parent.name)

    def test_check_refuses_the_title(self, planner: PlanHarness, leaking: Path) -> None:
        result = planner.check(leaking)

        assert result.code == 1
        assert 'the title of plan' in result.err
        assert 'reads as a secret' in result.err
        assert 'hunter2' not in result.err


class TestCasesOfANewPlan:
    @pytest.fixture
    def broken(self, grounded: Path) -> Path:
        edit_record(grounded.joinpath('case.md'), ('kind: known', 'kind: guessed'))
        return grounded

    def test_a_plan_with_no_case_is_refused(self, planner: PlanHarness) -> None:
        result = planner.init()

        assert result.code == 1
        assert 'no case is named' in result.err

    def test_a_plan_on_an_unknown_case_is_refused_and_nothing_written(
        self, planner: PlanHarness, grounded: Path
    ) -> None:
        before = list_tree(planner.root)

        result = planner.init(grounded.name, '20261126-no-such-case')

        assert result.code == 1
        state = grounded.resolve().parent
        assert f'case 20261126-no-such-case is not under {state}/' in result.err
        assert list_tree(planner.root) == before

    @case_path_cases()
    def test_a_path_into_a_case_is_refused_with_the_id_to_give(
        self, planner: PlanHarness, grounded: Path, inside: str
    ) -> None:
        result = planner.init(f'{grounded}/{inside}')

        assert result.code == 1
        assert f'Give the id alone: {grounded.name}.' in result.err

    def test_a_path_to_no_case_is_refused_with_the_directory_that_was_searched(
        self, planner: PlanHarness, grounded: Path
    ) -> None:
        state = grounded.resolve().parent

        result = planner.init(f'{state}/20261126-no-such-case/case.md')

        assert result.code == 1
        assert f'is a path that leads to no case in {state}/' in result.err

    def test_a_case_that_cannot_be_read_is_named_with_its_directory(
        self, planner: PlanHarness, broken: Path
    ) -> None:
        result = planner.init(broken.name)

        assert result.code == 1
        assert f'the case in {broken.resolve()} cannot be read' in result.err


class TestCheck:
    def check_edited(self, planner: PlanHarness, plan: Path, *edits: tuple[str, str]) -> CliRun:
        plan.write_text(edit_plan(plan.read_text(encoding='utf-8'), edits), 'utf-8')
        return planner.check(plan)

    def test_a_written_plan_passes_and_counts_its_grounds(
        self, planner: PlanHarness, written: Path
    ) -> None:
        result = planner.check(written)

        assert result.code == 0, result.err
        assert result.out == f'checked {written}: 1 criteria rest on 2 findings\n'

    def test_the_directory_of_a_plan_is_checked_as_its_plan(
        self, planner: PlanHarness, written: Path
    ) -> None:
        assert planner.check(written.parent).code == 0

    def test_a_fresh_plan_names_each_empty_section(self, planner: PlanHarness, plan: Path) -> None:
        result = planner.check(plan)

        assert result.code == 1
        assert all(f'"## {title}" is empty' in result.err for title in ('Intent', 'Tasks'))

    def test_an_unfit_finding_id_is_named_with_its_line(
        self, planner: PlanHarness, written: Path
    ) -> None:
        edited = CRITERION.replace('C1.e2', 'C1.e9')
        result = self.check_edited(planner, written, (CRITERION, edited))
        line = find_line_number(written.read_text(encoding='utf-8'), edited)

        assert result.code == 1
        assert f'line {line}: C1.e9 is not a finding of its case' in result.err

    def test_a_bare_lights_value_is_refused_with_the_quotes_to_add(
        self, planner: PlanHarness, written: Path
    ) -> None:
        result = self.check_edited(planner, written, ('lights: null', 'lights: on'))

        assert result.code == 1
        assert 'write lights: "on" or lights: "off" with the quotes' in result.err

    def test_a_secret_the_issue_would_show_is_refused(
        self, planner: PlanHarness, written: Path
    ) -> None:
        leak = 'Sign in with password = hunter2hunter2'
        result = self.check_edited(planner, written, (SOUND_SECTIONS['Approach'], leak))

        assert result.code == 1
        assert 'reads as a secret' in result.err

    def test_check_writes_nothing(self, planner: PlanHarness, written: Path) -> None:
        before = written.read_bytes()

        planner.check(written)

        assert written.read_bytes() == before


class TestCheckedNames:
    @pytest.fixture
    def copied(self, written: Path) -> Path:
        directory = written.parent.with_name(f'{written.parent.name}-2')
        directory.mkdir()
        return written.copy_into(directory)

    @pytest.fixture
    def pathed(self, grounded: Path, written: Path) -> Path:
        edit_record(written, (f'C1: {grounded.name}', f'C1: {grounded}/case.md'))
        return written

    def test_a_copy_of_a_plan_is_refused_with_the_id_of_its_own_directory(
        self, planner: PlanHarness, copied: Path
    ) -> None:
        result = planner.check(copied)

        assert result.code == 1
        assert f'write id: {copied.parent.name}.' in result.err

    def test_a_case_named_by_its_path_is_refused_with_the_id_to_write(
        self, planner: PlanHarness, grounded: Path, pathed: Path
    ) -> None:
        result = planner.check(pathed)

        assert result.code == 1
        assert f'Give the id alone: {grounded.name}.' in result.err
