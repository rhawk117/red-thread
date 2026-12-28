"""The case file, plan, epic and brief command lines over real git repositories and one gh."""

from typing import TYPE_CHECKING

import pytest
from red_thread_plans.briefs.factory import Briefs
from red_thread_plans.epics.factory import Epics
from red_thread_plans.factory import Plans

from tests.casefile.commands.cli import CliHarness
from tests.casefile.launcher.children import ChildRunner
from tests.casefile.ledger.builders import KNOWN, QUEUE_LINES, QUEUE_PATH
from tests.casefile.ledger.git_repository import create_empty_repository
from tests.core.timekeeping.clock import FixedClock
from tests.plans.briefs.builders import FIRST
from tests.plans.commands.cli import BriefHarness, EpicHarness, PlanHarness, Terminal
from tests.plans.commands.loop import PublishingLoop
from tests.plans.commands.records import (
    DECISION,
    open_accepted_plan,
    open_stacked_epic,
    read_issue,
)
from tests.plans.document.builders import TITLE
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


@pytest.fixture
def worktree(tmp_path: Path) -> GitRepository:
    repository = create_empty_repository(tmp_path.joinpath('worktree'))
    repository.write(QUEUE_PATH, ''.join(f'{line}\n' for line in QUEUE_LINES))
    repository.commit('add the queue')
    return repository


@pytest.fixture
def briefs(worktree: GitRepository, terminal: Terminal, plans: Plans) -> BriefHarness:
    return BriefHarness(root=worktree.root, terminal=terminal, briefs=Briefs(plans=plans))


@pytest.fixture
def plan(planner: PlanHarness, grounded: Path) -> Path:
    return open_accepted_plan(planner, grounded, TITLE)


@pytest.fixture
def publishing(
    planner: PlanHarness, hub: FakeHub, runner: ChildRunner, plan: Path
) -> PublishingLoop:
    loop = PublishingLoop(line=planner, hub=hub, runner=runner, path=plan)
    loop.settle('publish')
    return loop


@pytest.fixture
def issue(publishing: PublishingLoop) -> str:
    return read_issue(publishing.path)


@pytest.fixture
def ticket(briefs: BriefHarness, issue: str) -> Path:
    return briefs.open(issue)


@pytest.fixture
def first(briefs: BriefHarness, ticket: Path) -> Path:
    return briefs.add(ticket, FIRST)
