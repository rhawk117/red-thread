"""The command line for a ticket's briefs: read its issue, start a brief, and check them all."""

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

from cyclopts import Parameter
from red_thread_core.cli import EXIT_OK, run_app
from red_thread_core.cli import create_app as create_shared_app

from red_thread_plans.briefs.domain import TICKET_FILE
from red_thread_plans.briefs.factory import Briefs
from red_thread_plans.briefs.views import write_cut, write_pulled
from red_thread_plans.cli import TitleGuard

if TYPE_CHECKING:
    from collections.abc import Sequence

    from cyclopts import App

PROGRAM = 'redthread-brief'
ADD_OPTIONS = ('--ticket', '--title')

type IssueOption = Annotated[
    str, Parameter(help='the issue of the ticket to build: its number, or its URL')
]
type RootOption = Annotated[
    Path,
    Parameter(help='the root of the worktree the ticket is built in, by default this directory'),
]
type TicketOption = Annotated[
    Path, Parameter(help='the ticket.md that pull printed, or the directory that holds it')
]
type TitleOption = Annotated[
    str,
    TitleGuard(options=ADD_OPTIONS).create_parameter('what the task delivers, as one line'),
]


@Parameter(name='*')
@dataclass(slots=True, kw_only=True, frozen=True)
class PullArguments:
    issue: IssueOption
    root: RootOption = Path()


@Parameter(name='*')
@dataclass(slots=True, kw_only=True, frozen=True)
class TicketArguments:
    ticket: TicketOption

    @property
    def path(self) -> Path:
        return self.ticket.joinpath(TICKET_FILE) if self.ticket.is_dir() else self.ticket


@Parameter(name='*')
@dataclass(slots=True, kw_only=True, frozen=True)
class AddArguments(TicketArguments):
    title: TitleOption


@dataclass(slots=True, kw_only=True, frozen=True)
class PullCommand:
    briefs: Briefs
    name: str = 'pull'
    summary: str = "read a ticket's issue into ticket.md and print what it asks for"

    def run(self, arguments: PullArguments) -> int:
        print(write_pulled(self.briefs.open_puller(arguments.root).pull(arguments.issue)))
        return EXIT_OK


@dataclass(slots=True, kw_only=True, frozen=True)
class AddCommand:
    briefs: Briefs
    name: str = 'add'
    summary: str = 'write the next brief of a ticket with its frontmatter and section headings'

    def run(self, arguments: AddArguments) -> int:
        print(f'created {self.briefs.open_keeper(arguments.path).add(arguments.title)}')
        return EXIT_OK


@dataclass(slots=True, kw_only=True, frozen=True)
class CheckCommand:
    briefs: Briefs
    name: str = 'check'
    summary: str = "read a ticket's briefs, report every fault and print the order to run them in"

    def run(self, arguments: TicketArguments) -> int:
        keeper = self.briefs.open_keeper(arguments.path)
        print(f'checked {keeper.shelf.ticket_path.parent}: {write_cut(keeper.load())}')
        return EXIT_OK


def create_app(briefs: Briefs | None = None) -> App:
    briefs = briefs or Briefs()
    commands = (
        PullCommand(briefs=briefs),
        AddCommand(briefs=briefs),
        CheckCommand(briefs=briefs),
    )
    return create_shared_app(PROGRAM, "A ticket's briefs in red-thread.", commands)


def main(argv: Sequence[str] | None = None) -> int:
    return run_app(PROGRAM, create_app(), argv)
