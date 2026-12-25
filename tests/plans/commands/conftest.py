"""The case file, plan and epic command lines over one real git repository and a gh of its own."""

from typing import TYPE_CHECKING

import pytest
from red_thread_plans.epics.factory import Epics
from red_thread_plans.factory import Plans

from tests.casefile.commands.cli import CliHarness
from tests.casefile.launcher.children import ChildRunner
from tests.casefile.ledger.builders import KNOWN
from tests.core.timekeeping.clock import FixedClock
from tests.plans.commands.cli import EpicHarness, PlanHarness, Terminal
from tests.plans.commands.records import DECISION, open_stacked_epic
from tests.plans.issues.hub import FakeHub

if TYPE_CHECKING:
    from pathlib import Path

    from tests.casefile.ledger.git_repository import GitRepository
    from tests.plans.commands.records import StackedEpic


@pytest.fixture
def cli(
    git_repository: GitRepository,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> CliHarness:
    return CliHarness(git=git_repository, capsys=capsys, monkeypatch=monkeypatch)


@pytest.fixture
def case(cli: CliHarness) -> Path:
    return cli.init()


@pytest.fixture
def grounded(cli: CliHarness, case: Path) -> Path:
    cli.write(case, KNOWN, DECISION)
    return case


@pytest.fixture
def hub(tmp_path: Path) -> FakeHub:
    return FakeHub(directory=tmp_path.joinpath('hub')).install()


@pytest.fixture
def runner(tmp_path: Path) -> ChildRunner:
    return ChildRunner(cwd=tmp_path)


@pytest.fixture
def terminal(capsys: pytest.CaptureFixture[str]) -> Terminal:
    return Terminal(capsys=capsys)


@pytest.fixture
def plans(hub: FakeHub) -> Plans:
    return Plans(clock=FixedClock(), gh=str(hub.program))


@pytest.fixture
def planner(git_repository: GitRepository, terminal: Terminal, plans: Plans) -> PlanHarness:
    return PlanHarness(root=git_repository.root, terminal=terminal, plans=plans)


@pytest.fixture
def epics(git_repository: GitRepository, terminal: Terminal, plans: Plans) -> EpicHarness:
    return EpicHarness(root=git_repository.root, terminal=terminal, epics=Epics(plans=plans))


@pytest.fixture
def stacked(epics: EpicHarness, planner: PlanHarness, grounded: Path) -> StackedEpic:
    return open_stacked_epic(epics, planner, grounded)
