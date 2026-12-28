"""Drives the plan, epic and brief command lines in-process and reports what a caller sees."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from red_thread_core.cli import run_app
from red_thread_plans.briefs.cli import PROGRAM as BRIEF_PROGRAM
from red_thread_plans.briefs.cli import create_app as create_brief_app
from red_thread_plans.briefs.factory import Briefs
from red_thread_plans.cli import PROGRAM as PLAN_PROGRAM
from red_thread_plans.cli import create_app as create_plan_app
from red_thread_plans.epics.cli import PROGRAM as EPIC_PROGRAM
from red_thread_plans.epics.cli import create_app as create_epic_app
from red_thread_plans.epics.factory import Epics
from red_thread_plans.factory import Plans

from tests.casefile.commands.cli import CliRun
from tests.plans.document.builders import TITLE
from tests.plans.epics.builders import BASE
from tests.plans.epics.builders import TITLE as EPIC_TITLE

if TYPE_CHECKING:
    from collections.abc import Sequence

    import pytest
    from cyclopts import App


def name_cases(case_ids: Sequence[str]) -> list[str]:
    return [token for case_id in case_ids for token in ('--case', case_id)]


def read_created(result: CliRun) -> Path:
    assert result.code == 0, result.err
    return Path(result.out.splitlines()[0].removeprefix('created '))


@dataclass(slots=True, kw_only=True, frozen=True)
class Terminal:
    capsys: pytest.CaptureFixture[str]

    def run(self, program: str, app: App, argv: Sequence[str]) -> CliRun:
        code = run_app(program, app, argv)
        captured = self.capsys.readouterr()
        return CliRun(code=code, out=captured.out, err=captured.err)


@dataclass(slots=True, kw_only=True, frozen=True)
class PlanHarness:
    root: Path
    terminal: Terminal
    plans: Plans = field(default_factory=Plans)

    def run(self, *argv: str) -> CliRun:
        return self.terminal.run(PLAN_PROGRAM, create_plan_app(self.plans), argv)

    def ask(self, command: str, plan: Path) -> CliRun:
        return self.run(command, '--plan', str(plan))

    def init(self, *case_ids: str, title: str = TITLE) -> CliRun:
        return self.run('init', '--root', str(self.root), '--title', title, *name_cases(case_ids))

    def open(self, *case_ids: str, title: str = TITLE) -> Path:
        return read_created(self.init(*case_ids, title=title))

    def check(self, plan: Path) -> CliRun:
        return self.ask('check', plan)


@dataclass(slots=True, kw_only=True, frozen=True)
class EpicHarness:
    root: Path
    terminal: Terminal
    epics: Epics = field(default_factory=Epics)

    def run(self, *argv: str) -> CliRun:
        return self.terminal.run(EPIC_PROGRAM, create_epic_app(self.epics), argv)

    def ask(self, command: str, epic: Path) -> CliRun:
        return self.run(command, '--epic', str(epic))

    def init(self, *case_ids: str, title: str = EPIC_TITLE) -> CliRun:
        named = ('--title', title, '--base', BASE)
        return self.run('init', '--root', str(self.root), *named, *name_cases(case_ids))

    def open(self, *case_ids: str, title: str = EPIC_TITLE) -> Path:
        return read_created(self.init(*case_ids, title=title))

    def check(self, epic: Path) -> CliRun:
        return self.ask('check', epic)


@dataclass(slots=True, kw_only=True, frozen=True)
class BriefHarness:
    root: Path
    terminal: Terminal
    briefs: Briefs = field(default_factory=Briefs)

    @property
    def home(self) -> Path:
        return self.root.joinpath('.red-thread', 'briefs')

    def run(self, *argv: str) -> CliRun:
        return self.terminal.run(BRIEF_PROGRAM, create_brief_app(self.briefs), argv)

    def pull(self, issue: str) -> CliRun:
        return self.run('pull', '--root', str(self.root), f'--issue={issue}')

    def open(self, issue: str) -> Path:
        pulled = self.pull(issue)
        assert pulled.code == 0, pulled.err
        (ticket,) = self.home.glob('*/ticket.md')
        return ticket

    def add(self, ticket: Path, title: str) -> Path:
        return read_created(self.run('add', '--ticket', str(ticket), '--title', title))

    def check(self, ticket: Path) -> CliRun:
        return self.run('check', '--ticket', str(ticket))
