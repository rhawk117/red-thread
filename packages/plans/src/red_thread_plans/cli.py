"""The command line for a ticket's plan: start it, check it, publish its issue and close it."""

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

from cyclopts import Parameter
from red_thread_casefile.domain import STATE_DIRECTORY, build_case_id
from red_thread_core.cli import EXIT_OK, run_app
from red_thread_core.cli import create_app as create_shared_app

from red_thread_plans.domain import PLAN_FILE, TICKET_HOME, Opening
from red_thread_plans.errors import UntitledError
from red_thread_plans.factory import Plans, locate
from red_thread_plans.issues.views import write_report

if TYPE_CHECKING:
    from collections.abc import Sequence

    from cyclopts import App

PROGRAM = 'redthread-plan'
INIT_OPTIONS = ('--title', '--case', '--root', '--slug')


@dataclass(slots=True, kw_only=True, frozen=True)
class TitleGuard:
    options: tuple[str, ...] = INIT_OPTIONS

    def refuse_option(self, title: str) -> None:
        if title.partition('=')[0] in self.options:
            raise UntitledError(taken=title)

    def create_parameter(self, description: str) -> Parameter:
        return Parameter(help=description, allow_leading_hyphen=True, validator=self.refuse_option)


type PlanOption = Annotated[
    Path, Parameter(help='the plan.md that init printed, or the directory that holds it')
]
type TitleOption = Annotated[
    str, TitleGuard().create_parameter('what the ticket delivers, as one line')
]
type CaseOption = Annotated[
    tuple[str, ...], Parameter(help='a case under .red-thread/ the plan rests on; repeat it')
]
type RootOption = Annotated[str, Parameter(help='the repository root, by default this directory')]
type SlugOption = Annotated[
    str | None, Parameter(help='words for the plan id, by default taken from the title')
]


@Parameter(name='*')
@dataclass(slots=True, kw_only=True, frozen=True)
class InitArguments:
    title: TitleOption
    case: CaseOption = ()
    root: RootOption = '.'
    slug: SlugOption = None


@Parameter(name='*')
@dataclass(slots=True, kw_only=True, frozen=True)
class PlanArguments:
    plan: PlanOption


def locate_plan(path: Path) -> Path:
    return path.joinpath(PLAN_FILE) if path.is_dir() else path


@dataclass(slots=True, kw_only=True, frozen=True)
class InitCommand:
    plans: Plans
    name: str = 'init'
    summary: str = "write a ticket's plan.md with its frontmatter, beside the cases it rests on"

    def run(self, arguments: InitArguments) -> int:
        plan_id = build_case_id(self.plans.clock.now(), arguments.slug or arguments.title)
        root = Path(arguments.root)
        path = root.joinpath(STATE_DIRECTORY, TICKET_HOME, plan_id, PLAN_FILE)
        opening = Opening(id=plan_id, title=arguments.title, case_ids=arguments.case)
        created = self.plans.open_planner(path).open(opening)
        print(f'created {created}')
        return EXIT_OK


@dataclass(slots=True, kw_only=True, frozen=True)
class CheckCommand:
    plans: Plans
    name: str = 'check'
    summary: str = 'read a plan and report every fault; writes nothing'

    def run(self, arguments: PlanArguments) -> int:
        path = locate_plan(arguments.plan)
        checked = self.plans.open_publisher(path).check()
        counts = f'{checked.criteria} criteria rest on {checked.findings} findings'
        print(f'checked {locate(path).file}: {counts}')
        return EXIT_OK


@dataclass(slots=True, kw_only=True, frozen=True)
class PublishCommand:
    plans: Plans
    name: str = 'publish'
    summary: str = "write the plan's issue body and print the gh commands that bring it in step"

    def run(self, arguments: PlanArguments) -> int:
        path = locate_plan(arguments.plan)
        print(write_report(self.plans.open_publisher(path).publish(), locate(path).root))
        return EXIT_OK


@dataclass(slots=True, kw_only=True, frozen=True)
class CloseCommand:
    plans: Plans
    name: str = 'close'
    summary: str = "print the gh command that closes the plan's issue once its pull request merged"

    def run(self, arguments: PlanArguments) -> int:
        path = locate_plan(arguments.plan)
        print(write_report(self.plans.open_publisher(path).close(), locate(path).root))
        return EXIT_OK


def create_app(plans: Plans | None = None) -> App:
    plans = plans or Plans()
    commands = (
        InitCommand(plans=plans),
        CheckCommand(plans=plans),
        PublishCommand(plans=plans),
        CloseCommand(plans=plans),
    )
    return create_shared_app(PROGRAM, "A ticket's plan in red-thread.", commands)


def main(argv: Sequence[str] | None = None) -> int:
    return run_app(PROGRAM, create_app(), argv)
