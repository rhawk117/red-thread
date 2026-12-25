"""A plan in a .red-thread that is a link belongs to the repository, and out/ may not be one."""

from typing import TYPE_CHECKING

import pytest
from red_thread_casefile.domain import shorten_head

from tests.plans.commands.records import open_accepted_plan
from tests.plans.document.builders import TITLE

if TYPE_CHECKING:
    from pathlib import Path

    from tests.casefile.ledger.git_repository import GitRepository
    from tests.plans.commands.cli import EpicHarness, PlanHarness


@pytest.fixture
def elsewhere(git_repository: GitRepository) -> Path:
    directory = git_repository.root.parent.joinpath('elsewhere')
    directory.mkdir()
    return directory


@pytest.fixture
def linked(git_repository: GitRepository, elsewhere: Path) -> GitRepository:
    link = git_repository.root.joinpath('.red-thread')
    link.symlink_to(elsewhere, target_is_directory=True)
    return git_repository


class TestLinkedState:
    def assert_belongs_to(self, repository: GitRepository, record: Path) -> None:
        assert record.is_relative_to(repository.root.joinpath('.red-thread'))
        assert shorten_head(repository.head) in record.read_text(encoding='utf-8')
        assert repository.run('status', '--porcelain') == ''

    def test_a_plan_records_the_head_of_the_repository(
        self, linked: GitRepository, planner: PlanHarness, grounded: Path
    ) -> None:
        self.assert_belongs_to(linked, planner.open(grounded.name))

    def test_an_epic_records_the_head_of_the_repository(
        self, linked: GitRepository, epics: EpicHarness, grounded: Path
    ) -> None:
        self.assert_belongs_to(linked, epics.open(grounded.name))

    def test_check_names_the_plan_under_the_repository(
        self, linked: GitRepository, planner: PlanHarness, grounded: Path
    ) -> None:
        plan = open_accepted_plan(planner, grounded, TITLE)

        result = planner.check(plan)

        assert result.out.startswith(f'checked {linked.root.joinpath(".red-thread")}'), result.err


class TestLinkedBodies:
    @pytest.fixture
    def plan(self, planner: PlanHarness, grounded: Path, elsewhere: Path) -> Path:
        plan = open_accepted_plan(planner, grounded, TITLE)
        plan.parent.joinpath('out').symlink_to(elsewhere, target_is_directory=True)
        return plan

    def test_a_body_is_not_written_through_a_link(
        self, planner: PlanHarness, plan: Path, elsewhere: Path
    ) -> None:
        result = planner.ask('publish', plan)

        assert (result.code, result.out) == (1, '')
        assert f'{plan.parent.joinpath("out")} is a symlink' in result.err
        assert list(elsewhere.iterdir()) == []
