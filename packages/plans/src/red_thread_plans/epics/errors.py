"""Every way an epic is refused, worded as the fix to apply."""

from typing import TYPE_CHECKING

from red_thread_plans.errors import QUOTING, PlanError

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from red_thread_plans.domain import Frontmatter
    from red_thread_plans.epics.domain import Claim, EpicTicket, TicketFault

FIELDS = 'id, title, status, revision, created, head, base, cases and issue'
TICKET_KEYS = 'delivers, why, worktree, owns, after, plan and dropped'


class EpicShapeError(PlanError):
    def __init__(self, *, reason: str, hint: str | None = None) -> None:
        self.reason = reason
        self.hint = hint
        fix = hint or f'Keep the frontmatter that init wrote: the keys {FIELDS}. {QUOTING}'
        super().__init__(f'the epic cannot be read: {reason}. {fix}.')


class EpicRejectedError(PlanError):
    def __init__(self, *, problems: Sequence[PlanError]) -> None:
        self.problems = tuple(problems)
        listed = '\n'.join(f'- {problem}' for problem in self.problems)
        super().__init__(
            f'the epic is not sound. Fix each problem below, then check again.\n{listed}'
        )


class TicketShapeError(PlanError):
    def __init__(self, *, fault: TicketFault) -> None:
        self.ticket = fault.slug
        self.line = fault.line
        self.reason = fault.reason
        super().__init__(
            f'line {fault.line}: ticket {fault.slug} cannot be read: {fault.reason}. Write it as'
            f' "### {fault.slug}" over one ```yaml block with the keys {TICKET_KEYS}. {QUOTING}.'
        )


class StrayTicketTextError(PlanError):
    def __init__(self, *, line: int) -> None:
        self.line = line
        super().__init__(
            f'line {line}: this text under "## Tickets" stands above the first ticket, so nothing'
            ' reads it. A ticket opens with "### ", a space and its slug; prose goes in Intent.'
        )


class NoTicketsError(PlanError):
    def __init__(self) -> None:
        super().__init__(
            'the epic has no ticket. Write each under "## Tickets", as "### " and its slug'
            ' over a ```yaml block.'
        )


class InvalidSlugError(PlanError):
    def __init__(self, *, line: int, field: str, slug: str) -> None:
        self.line = line
        self.field = field
        self.slug = slug
        super().__init__(
            f'line {line}: {field} {slug!r} is not a slug such as plan-record. Use lowercase words'
            ' joined by hyphens.'
        )


class DuplicateNameError(PlanError):
    def __init__(self, *, field: str, name: str) -> None:
        self.field = field
        self.name = name
        super().__init__(f'two tickets share the {field} {name}. Give each its own.')


class SharedValueError(PlanError):
    def __init__(self, *, field: str, value: str, holders: Sequence[str]) -> None:
        self.field = field
        self.value = value
        self.holders = tuple(holders)
        super().__init__(
            f'{" and ".join(self.holders)} share the {field} {value}. Give each its own.'
        )


class NestedBranchError(PlanError):
    def __init__(self, *, outer: str, inner: str, holders: tuple[str, str]) -> None:
        self.outer = outer
        self.inner = inner
        self.holders = holders
        above, below = holders
        super().__init__(
            f'{above} uses the branch {outer} and {below} uses {inner}. Git cannot hold both,'
            f' because {outer} would have to be a branch and a directory of branches. Rename one,'
            ' or write status: done in the plan of the one whose work has landed.'
        )


class MissingOwnsError(PlanError):
    def __init__(self, *, ticket: EpicTicket) -> None:
        self.ticket = ticket.slug
        self.line = ticket.line
        super().__init__(
            f'line {ticket.line}: ticket {ticket.slug} owns no path. List in owns the files it may'
            ' change.'
        )


class InvalidOwnedPathError(PlanError):
    def __init__(self, *, ticket: EpicTicket, owned: str, reason: str) -> None:
        self.ticket = ticket.slug
        self.line = ticket.line
        self.owned = owned
        self.reason = reason
        super().__init__(
            f'line {ticket.line}: ticket {ticket.slug} owns {owned!r}, which {reason}. Write a path'
            ' from the repository root, with *, ? and ** as wildcards and dir/ for a whole'
            ' directory.'
        )


class GroundlessTicketError(PlanError):
    def __init__(self, *, ticket: EpicTicket) -> None:
        self.ticket = ticket.slug
        self.line = ticket.line
        super().__init__(
            f'line {ticket.line}: the why of ticket {ticket.slug} names no finding. End it with the'
            ' finding ids of the decision or known findings that require it, such as (C1.e4).'
        )


class UnknownDependencyError(PlanError):
    def __init__(self, *, ticket: EpicTicket, dependency: str) -> None:
        self.ticket = ticket.slug
        self.line = ticket.line
        self.dependency = dependency
        super().__init__(
            f'line {ticket.line}: ticket {ticket.slug} comes after {dependency}, which is not a'
            ' live ticket of this epic.'
        )


class CrossWorktreeDependencyError(PlanError):
    def __init__(self, *, ticket: EpicTicket, dependency: EpicTicket) -> None:
        self.ticket = ticket.slug
        self.line = ticket.line
        self.dependency = dependency.slug
        super().__init__(
            f'line {ticket.line}: ticket {ticket.slug} in worktree {ticket.worktree} comes after'
            f' {dependency.slug} in worktree {dependency.worktree}. Tickets that depend on each'
            ' other share a worktree: move one.'
        )


class DependencyCycleError(PlanError):
    def __init__(self, *, cycle: Sequence[str]) -> None:
        self.cycle = tuple(cycle)
        arrows = ' -> '.join(self.cycle)
        super().__init__(
            f'the tickets wait for each other in a cycle: {arrows}, where each comes after the'
            ' next. Drop one dependency, or merge the tickets.'
        )


class WorktreeCollisionError(PlanError):
    def __init__(self, *, first: Claim, second: Claim, example: str) -> None:
        self.first = first
        self.second = second
        self.example = example
        super().__init__(
            f'worktrees {first.worktree} and {second.worktree} can both change {example}: ticket'
            f' {first.ticket} owns {first.owned} and ticket {second.ticket} owns {second.owned}.'
            ' Narrow the paths, or put the two tickets in one worktree.'
        )


class UnknownTicketPlanError(PlanError):
    def __init__(self, *, ticket: EpicTicket) -> None:
        self.ticket = ticket.slug
        self.line = ticket.line
        self.plan = ticket.plan
        super().__init__(
            f'line {ticket.line}: ticket {ticket.slug} names plan {ticket.plan}, which is not under'
            ' .red-thread/tickets/. Write the id that redthread-plan init printed, or null.'
        )


class UnlinkedPlanError(PlanError):
    def __init__(self, *, ticket: EpicTicket, epic: str) -> None:
        self.ticket = ticket.slug
        self.line = ticket.line
        self.epic = epic
        super().__init__(
            f'line {ticket.line}: plan {ticket.plan} of ticket {ticket.slug} does not name this'
            f' epic. Write epic: {epic} in the frontmatter of its plan.md.'
        )


def get_unclaimed_fix(plan: str, record: Frontmatter) -> str:
    release = 'write epic: null in the frontmatter of its plan.md'
    if record.is_done:
        return f'Its work is done, so keep a ticket block with plan: {plan}, or {release}.'

    claim = f'Write plan: {plan} in the block of its ticket'
    if record.issue is None:
        return f'{claim}, or {release}.'

    return (
        f'{claim}, or give the plan a block of its own that says dropped and why: publish then'
        f' closes {record.issue} and takes the links to it away.'
    )


class UnclaimedPlanError(PlanError):
    def __init__(self, *, plan: str, record: Frontmatter) -> None:
        self.plan = plan
        self.issue = record.issue
        self.status = record.status
        fix = get_unclaimed_fix(plan, record)
        super().__init__(f'plan {plan} names this epic, and no ticket names the plan. {fix}')


class TicketPlanError(PlanError):
    def __init__(self, *, ticket: str, path: Path, reason: str) -> None:
        self.ticket = ticket
        self.path = path
        self.reason = reason
        super().__init__(f'ticket {ticket}, {path}: {reason}')
