"""Every way a ticket cannot be read back or a brief is refused, worded as the fix to apply."""

from typing import TYPE_CHECKING

from red_thread_plans.errors import QUOTING, PlanError

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

FIELDS = (
    'schema, ticket, revision, task, title, head, depends_on, owns, meets, acceptance, verify,'
    ' agent, skills and mcp_tools'
)


class UnknownIssueError(PlanError):
    def __init__(self, *, issue: str) -> None:
        self.issue = issue
        super().__init__(
            f'{issue!r} is not an issue. Pass the number of the ticket, such as 42, or its URL.'
        )


class MissingRootError(PlanError):
    def __init__(self, *, root: Path) -> None:
        self.root = root
        super().__init__(
            f'there is no directory at {root}. Pass the root of the worktree the ticket is built'
            ' in.'
        )


class NotTicketError(PlanError):
    def __init__(self, *, issue: str, reason: str) -> None:
        self.issue = issue
        self.reason = reason
        super().__init__(
            f'{issue} cannot be read as a ticket: {reason}. Pass the issue of one ticket that'
            ' redthread-plan or redthread-epic published, not the issue of the epic. If its text'
            ' was edited by hand, its planner runs publish again to put it back.'
        )


class ClosedTicketError(PlanError):
    def __init__(self, *, issue: str) -> None:
        self.issue = issue
        super().__init__(
            f'{issue} is closed: its work landed, or it was dropped. Ask the owner before you'
            ' build it.'
        )


class MisplacedTicketError(PlanError):
    def __init__(self, *, path: Path) -> None:
        self.path = path
        super().__init__(
            f'{path} is not where pull writes a ticket, which is'
            ' .red-thread/briefs/<plan-id>/ticket.md. Pass the path that pull printed.'
        )


class UnpulledTicketError(PlanError):
    def __init__(self, *, path: Path) -> None:
        self.path = path
        super().__init__(f'there is no ticket at {path}. Run redthread-brief pull first.')


class TicketCopyError(PlanError):
    def __init__(self, *, path: Path, reason: str) -> None:
        self.path = path
        self.reason = reason
        super().__init__(
            f'{path} cannot be read: {reason}. It is a copy of the issue that nobody edits: run'
            ' redthread-brief pull again.'
        )


class BriefExistsError(PlanError):
    def __init__(self, *, path: Path) -> None:
        self.path = path
        super().__init__(f'{path} already exists. Run add again for the next number.')


class BriefShapeError(PlanError):
    def __init__(self, *, reason: str, hint: str | None = None) -> None:
        self.reason = reason
        self.hint = hint
        fix = hint or f'Keep the frontmatter that add wrote: the keys {FIELDS}. {QUOTING}'
        super().__init__(f'the brief cannot be read: {reason}. {fix}.')


class BriefFaultError(PlanError):
    def __init__(self, *, name: str, problem: PlanError) -> None:
        self.name = name
        self.problem = problem
        super().__init__(f'{name}: {problem}')


class BriefsRejectedError(PlanError):
    def __init__(self, *, problems: Sequence[PlanError]) -> None:
        self.problems = tuple(problems)
        listed = '\n'.join(f'- {problem}' for problem in self.problems)
        super().__init__(
            f'the briefs are not sound. Fix each problem below, then check again.\n{listed}'
        )


class NoBriefsError(PlanError):
    def __init__(self) -> None:
        super().__init__('the ticket has no brief. Run redthread-brief add once for each task.')


class BriefNameError(PlanError):
    def __init__(self, *, name: str) -> None:
        self.name = name
        super().__init__(
            f'{name}.md is not named after a task, so nothing hands it out. Name it T and a number'
            ' that does not start with 0, such as T3.md, or move it out of this directory.'
        )


class MismatchedTaskError(PlanError):
    def __init__(self, *, task: str, name: str) -> None:
        self.task = task
        super().__init__(f'task {task!r} is not the name of the file. Write task: {name}.')


class WrongTicketError(PlanError):
    def __init__(self, *, ticket: int, expected: int) -> None:
        self.ticket = ticket
        self.expected = expected
        super().__init__(
            f'the brief is for issue {ticket}, and ticket.md beside it is issue {expected}. Write'
            f' ticket: {expected} if the brief belongs here, or delete it.'
        )


class StaleBriefError(PlanError):
    def __init__(self, *, revision: int, current: int) -> None:
        self.revision = revision
        self.current = current
        super().__init__(
            f'the brief was cut from revision {revision}, and the ticket is at revision {current}.'
            ' Read the brief against ticket.md, change it where the two differ, and write revision:'
            f' {current}.'
        )


class UnknownBriefError(PlanError):
    def __init__(self, *, dependency: str) -> None:
        self.dependency = dependency
        super().__init__(
            f'depends_on names {dependency}, and there is no {dependency}.md beside this brief.'
        )


class BriefCycleError(PlanError):
    def __init__(self, *, cycle: Sequence[str]) -> None:
        self.cycle = tuple(cycle)
        arrows = ' -> '.join(self.cycle)
        super().__init__(
            f'the briefs wait for each other in a cycle: {arrows}, where each depends on the next.'
            ' Drop one dependency, or merge the briefs.'
        )


class BriefPathError(PlanError):
    def __init__(self, *, owned: str, reason: str) -> None:
        self.owned = owned
        self.reason = reason
        super().__init__(
            f'owns lists {owned!r}, which {reason}. Write a path from the repository root, with *,'
            ' ? and ** as wildcards and dir/ for a whole directory.'
        )


class ForeignPathError(PlanError):
    def __init__(self, *, owned: str, allowed: Sequence[str]) -> None:
        self.owned = owned
        self.allowed = tuple(allowed)
        super().__init__(
            f'owns lists {owned}, and the ticket may change only {", ".join(allowed)}. Narrow the'
            ' path. A directory that is not there yet is written with a / at the end. If the work'
            ' needs a path outside the ticket, stop and ask: another ticket may own it.'
        )


class BriefCollisionError(PlanError):
    def __init__(self, *, first: str, second: str, example: str) -> None:
        self.first = first
        self.second = second
        self.example = example
        super().__init__(
            f'{first} and {second} can both change {example}, and neither waits for the other.'
            f' Narrow owns, or write depends_on: [{first}] in {second}.'
        )


class UnknownCriterionError(PlanError):
    def __init__(self, *, number: int, count: int) -> None:
        self.number = number
        self.count = count
        super().__init__(
            f'meets names criterion {number}, and the ticket has {count}, counted from 1 in the'
            ' order pull prints them.'
        )


class UnmetCriterionError(PlanError):
    def __init__(self, *, number: int, text: str) -> None:
        self.number = number
        self.text = text
        super().__init__(
            f'no brief meets criterion {number} of the ticket: {text} Write {number} in meets of'
            ' the brief that delivers it, or add a brief for it.'
        )


class NoAcceptanceError(PlanError):
    def __init__(self) -> None:
        super().__init__(
            'acceptance is empty. List what is true once the task is done, each something a command'
            ' or a reader of the diff can decide.'
        )


class NoVerifyError(PlanError):
    def __init__(self) -> None:
        super().__init__(
            'verify is not set. Write the one command that shows the task is done, in quotes.'
        )


class InvalidRouteError(PlanError):
    def __init__(self, *, field: str, name: str, reason: str) -> None:
        self.field = field
        self.name = name
        self.reason = reason
        super().__init__(f'{field} names {name!r}, which {reason}.')
