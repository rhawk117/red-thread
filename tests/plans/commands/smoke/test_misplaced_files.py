"""A file outside the directories init writes in is refused for that by both command lines."""

from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.params import as_labelled_params
from tests.plans.commands.records import write_plan

if TYPE_CHECKING:
    from tests.casefile.commands.cli import CliRun
    from tests.casefile.ledger.git_repository import GitRepository
    from tests.plans.commands.cli import EpicHarness, PlanHarness


def shallow_directory_cases() -> pytest.MarkDecorator:
    directories = {'root': '/', 'one-below': '/no-such', 'two-below': '/no-such/place'}
    return pytest.mark.parametrize(
        'directory', [pytest.param(Path(path), id=name) for name, path in directories.items()]
    )


def misplaced_directory_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'directory',
        as_labelled_params({
            'outside-the-state': 'docs/plans/cap',
            'no-directory-of-its-own': '.red-thread/tickets',
            'one-directory-too-deep': '.red-thread/tickets/caps/cap',
            'beside-the-cases': '.red-thread/cap',
        }),
    )


class TestMisplacedFile:
    def assert_refused_by_its_path(self, result: CliRun, path: Path) -> None:
        assert (result.code, result.out) == (1, '')
        assert f'{path} is not where init writes a plan or an epic' in result.err

    @shallow_directory_cases()
    def test_an_epic_there_is_refused(self, epics: EpicHarness, directory: Path) -> None:
        path = directory.joinpath('epic.md')

        self.assert_refused_by_its_path(epics.check(path), path)

    @shallow_directory_cases()
    def test_a_plan_there_is_refused(self, planner: PlanHarness, directory: Path) -> None:
        path = directory.joinpath('plan.md')

        self.assert_refused_by_its_path(planner.check(path), path)

    @misplaced_directory_cases()
    def test_a_plan_beside_the_tickets_is_refused(
        self, planner: PlanHarness, git_repository: GitRepository, directory: str
    ) -> None:
        path = git_repository.root.resolve().joinpath(directory, 'plan.md')

        self.assert_refused_by_its_path(planner.check(path), path)


class TestLinkedState:
    @pytest.fixture
    def linked(self, planner: PlanHarness, grounded: Path, tmp_path: Path) -> Path:
        plan = planner.open(grounded.name)
        write_plan(plan)
        state = grounded.parent
        moved = state.rename(tmp_path.joinpath('kept-elsewhere'))
        state.symlink_to(moved, target_is_directory=True)
        return state.joinpath(plan.relative_to(state.absolute()))

    def test_a_plan_behind_a_linked_state_directory_is_checked(
        self, planner: PlanHarness, linked: Path
    ) -> None:
        result = planner.check(linked)

        assert result.code == 0, result.err
