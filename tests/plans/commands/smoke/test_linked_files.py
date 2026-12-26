"""A plan reached through a link belongs to the repository, and out/ may not be a link."""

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


@pytest.fixture
def plan(planner: PlanHarness, grounded: Path) -> Path:
    return open_accepted_plan(planner, grounded, TITLE)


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
        self, linked: GitRepository, planner: PlanHarness, plan: Path
    ) -> None:
        result = planner.check(plan)

        assert result.out.startswith(f'checked {linked.root.joinpath(".red-thread")}'), result.err

    def test_a_path_that_names_no_red_thread_is_refused(
        self, linked: GitRepository, planner: PlanHarness, plan: Path
    ) -> None:
        behind = plan.resolve()

        result = planner.check(behind)

        assert not behind.is_relative_to(linked.root)
        assert (result.code, result.out) == (1, '')
        assert f'{behind} is not where init writes a plan or an epic' in result.err


class TestLinkToAPlan:
    @pytest.fixture
    def current(self, tmp_path: Path, plan: Path) -> Path:
        link = tmp_path.joinpath('current-plan')
        link.symlink_to(plan.parent, target_is_directory=True)
        return link

    def test_check_finds_the_cases_beside_the_plan(
        self, planner: PlanHarness, plan: Path, current: Path
    ) -> None:
        result = planner.check(current)

        assert (result.code, result.err) == (0, '')
        assert result.out.startswith(f'checked {plan}: ')


class TestLinkedBodies:
    @pytest.fixture
    def linked_out(self, plan: Path, elsewhere: Path) -> Path:
        out = plan.parent.joinpath('out')
        out.symlink_to(elsewhere, target_is_directory=True)
        return out

    def test_a_body_is_not_written_through_a_link(
        self, planner: PlanHarness, linked_out: Path, elsewhere: Path
    ) -> None:
        result = planner.ask('publish', linked_out.parent)

        assert (result.code, result.out) == (1, '')
        assert f'{linked_out} is a symlink' in result.err
        assert list(elsewhere.iterdir()) == []
