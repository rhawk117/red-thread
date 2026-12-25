"""A file too near the root to sit under .red-thread/ is refused by both command lines."""

from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from tests.casefile.commands.cli import CliRun
    from tests.plans.commands.cli import EpicHarness, PlanHarness


def shallow_directory_cases() -> pytest.MarkDecorator:
    directories = {'root': '/', 'one-below': '/no-such', 'two-below': '/no-such/place'}
    return pytest.mark.parametrize(
        'directory', [pytest.param(Path(path), id=name) for name, path in directories.items()]
    )


class TestMisplacedFile:
    def assert_refused_by_its_path(self, result: CliRun, path: Path) -> None:
        assert (result.code, result.out) == (1, '')
        assert f'{path} is not where init writes a {path.name}' in result.err

    @pytest.mark.regression
    @shallow_directory_cases()
    def test_an_epic_there_is_refused(self, epics: EpicHarness, directory: Path) -> None:
        path = directory.joinpath('epic.md')

        self.assert_refused_by_its_path(epics.check(path), path)

    @pytest.mark.regression
    @shallow_directory_cases()
    def test_a_plan_there_is_refused(self, planner: PlanHarness, directory: Path) -> None:
        path = directory.joinpath('plan.md')

        self.assert_refused_by_its_path(planner.check(path), path)
