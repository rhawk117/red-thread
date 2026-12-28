"""The command line for an epic: start it, check it, publish it, follow its work and close it."""

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

from cyclopts import Parameter
from cyclopts.validators import Number
from red_thread_casefile.domain import STATE_DIRECTORY
from red_thread_core.cli import EXIT_OK, run_app
from red_thread_core.cli import create_app as create_shared_app

from red_thread_plans.cli import INIT_OPTIONS as PLAN_INIT_OPTIONS
from red_thread_plans.cli import TitleGuard
from red_thread_plans.domain import EPIC_HOME
from red_thread_plans.epics.domain import EPIC_FILE, EpicOpening
from red_thread_plans.epics.factory import Epics
from red_thread_plans.epics.views import write_soundness
from red_thread_plans.factory import locate
from red_thread_plans.issues.views import write_report
from red_thread_plans.progress.pages import write_status
from red_thread_plans.progress.views import write_changes

if TYPE_CHECKING:
    from collections.abc import Sequence

    from cyclopts import App

PROGRAM = 'redthread-epic'
INIT_OPTIONS = (*PLAN_INIT_OPTIONS, '--base')
SECONDS_PER_MINUTE = 60

type EpicOption = Annotated[
    Path, Parameter(help='the epic.md that init printed, or the directory that holds it')
]
type TitleOption = Annotated[
    str, TitleGuard(options=INIT_OPTIONS).create_parameter('the goal of the epic, as one line')
]
type BaseOption = Annotated[
    str, Parameter(help='the branch the work lands on, such as the default branch')
]
type CaseOption = Annotated[
    tuple[str, ...], Parameter(help='a case under .red-thread/ the epic rests on; repeat it')
]
type RootOption = Annotated[str, Parameter(help='the repository root, by default this directory')]
type SlugOption = Annotated[
    str | None, Parameter(help='words for the epic id, by default taken from the title')
]

type EveryOption = Annotated[
    int, Parameter(validator=Number(gte=1), help='minutes between two reads of git and GitHub')
]


@Parameter(name='*')
@dataclass(slots=True, kw_only=True, frozen=True)
class InitArguments:
    title: TitleOption
    base: BaseOption
    case: CaseOption = ()
    root: RootOption = '.'
    slug: SlugOption = None


@Parameter(name='*')
@dataclass(slots=True, kw_only=True, frozen=True)
class EpicArguments:
    epic: EpicOption

    @property
    def path(self) -> Path:
        return self.epic.joinpath(EPIC_FILE) if self.epic.is_dir() else self.epic


@Parameter(name='*')
@dataclass(slots=True, kw_only=True, frozen=True)
class WatchArguments(EpicArguments):
    every: EveryOption = 5


@dataclass(slots=True, kw_only=True, frozen=True)
class InitCommand:
    epics: Epics
    name: str = 'init'
    summary: str = "write an epic's epic.md with its frontmatter, beside the cases it rests on"

    def run(self, arguments: InitArguments) -> int:
        epic_id = self.epics.plans.build_id(arguments.slug or arguments.title)
        path = Path(arguments.root).joinpath(STATE_DIRECTORY, EPIC_HOME, epic_id, EPIC_FILE)
        opening = EpicOpening(
            id=epic_id, title=arguments.title, base=arguments.base, case_ids=arguments.case
        )
        print(f'created {self.epics.open_planner(path).open(opening)}')
        return EXIT_OK


@dataclass(slots=True, kw_only=True, frozen=True)
class CheckCommand:
    epics: Epics
    name: str = 'check'
    summary: str = "read an epic, report every fault and print each worktree's stack"

    def run(self, arguments: EpicArguments) -> int:
        epic = self.epics.open_publisher(arguments.path).check()
        print(f'checked {locate(arguments.path).file}: {write_soundness(epic)}')
        return EXIT_OK


@dataclass(slots=True, kw_only=True, frozen=True)
class PublishCommand:
    epics: Epics
    name: str = 'publish'
    summary: str = 'write the issue bodies and print the gh commands that bring GitHub in step'

    def run(self, arguments: EpicArguments) -> int:
        path = arguments.path
        print(write_report(self.epics.open_publisher(path).publish(), locate(path).root))
        return EXIT_OK


@dataclass(slots=True, kw_only=True, frozen=True)
class CloseCommand:
    epics: Epics
    name: str = 'close'
    summary: str = 'print the gh commands that close the issues whose work has landed'

    def run(self, arguments: EpicArguments) -> int:
        path = arguments.path
        print(write_report(self.epics.open_publisher(path).close(), locate(path).root))
        return EXIT_OK


@dataclass(slots=True, kw_only=True, frozen=True)
class StatusCommand:
    epics: Epics
    name: str = 'status'
    summary: str = 'read how far each ticket is, write status.html beside the epic and print it'

    def run(self, arguments: EpicArguments) -> int:
        update = self.epics.open_monitor(arguments.path).refresh()
        print(f'wrote {update.page}\n\n{write_status(update.progress)}', end='')
        return EXIT_OK


@dataclass(slots=True, kw_only=True, frozen=True)
class WatchCommand:
    epics: Epics
    name: str = 'watch'
    summary: str = 'keep status.html up to date, and end once a ticket moved on, saying which'

    def run(self, arguments: WatchArguments) -> int:
        monitor = self.epics.open_monitor(arguments.path)
        update = monitor.watch(arguments.every * SECONDS_PER_MINUTE)
        parts = (f'wrote {update.page}', write_changes(update), write_status(update.progress))
        print('\n\n'.join(parts), end='')
        return EXIT_OK


def create_app(epics: Epics | None = None) -> App:
    epics = epics or Epics()
    commands = (
        InitCommand(epics=epics),
        CheckCommand(epics=epics),
        PublishCommand(epics=epics),
        StatusCommand(epics=epics),
        WatchCommand(epics=epics),
        CloseCommand(epics=epics),
    )
    return create_shared_app(PROGRAM, 'An epic and its tickets in red-thread.', commands)


def main(argv: Sequence[str] | None = None) -> int:
    return run_app(PROGRAM, create_app(), argv)
