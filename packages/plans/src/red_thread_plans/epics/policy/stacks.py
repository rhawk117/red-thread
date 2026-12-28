"""Where a ticket sits in its worktree's stack: what it is cut from and what it waits for."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from red_thread_plans.issues.domain import TicketPlace

if TYPE_CHECKING:
    from collections.abc import Mapping

    from red_thread_plans.domain import Frontmatter
    from red_thread_plans.epics.domain import EpicFrontmatter, EpicTicket

NO_PLAN = 'has no plan yet: take it through game-plan'
DRAFT_PLAN = (
    'has a draft plan: when a plan.md.accepted lies beside it, ask the owner whether to go on with'
    ' that revision or to put the accepted text back, and otherwise take it to its gate'
)
OUT_OF_DATE = 'is not up to date: nobody should build from it'


@dataclass(slots=True, kw_only=True, frozen=True)
class WorktreeStack:
    epic: EpicFrontmatter
    tickets: tuple[EpicTicket, ...]
    plans: Mapping[str, Frontmatter] = field(default_factory=dict)

    def is_done(self, ticket: EpicTicket) -> bool:
        plan = self.plans.get(ticket.slug)
        return plan is not None and plan.is_done

    def list_lower(self, ticket: EpicTicket) -> tuple[EpicTicket, ...]:
        return self.tickets[: self.tickets.index(ticket)]

    def list_upper(self, ticket: EpicTicket) -> tuple[EpicTicket, ...]:
        return self.tickets[self.tickets.index(ticket) + 1 :]

    def list_undone_lower(self, ticket: EpicTicket) -> tuple[EpicTicket, ...]:
        return tuple(lower for lower in self.list_lower(ticket) if not self.is_done(lower))

    def get_unready_reason(self, ticket: EpicTicket) -> str | None:
        plan = self.plans.get(ticket.slug)
        if plan is None:
            return NO_PLAN

        if plan.status == 'draft':
            return DRAFT_PLAN

        return None

    def get_waiting_reason(self, ticket: EpicTicket) -> str | None:
        unready = self.get_unready_reason(ticket)
        if unready is not None:
            return f'{ticket.label} {unready}'

        lower = ((other.slug, self.get_unready_reason(other)) for other in self.list_lower(ticket))
        blocked = (f'{slug}, which {reason}' for slug, reason in lower if reason is not None)
        first = next(blocked, None)
        return None if first is None else f'{ticket.label} is stacked on {first}'

    def get_waiting_line(self, ticket: EpicTicket) -> str | None:
        reason = self.get_waiting_reason(ticket)
        plan = self.plans.get(ticket.slug)
        if reason is None or plan is None or plan.issue is None:
            return reason

        return f'{reason}. Until then the issue of {ticket.label}, {plan.issue}, {OUT_OF_DATE}'

    def place(self, ticket: EpicTicket) -> TicketPlace:
        undone = self.list_undone_lower(ticket)
        below = self.plans[undone[-1].slug] if undone else None
        base = self.epic.base if below is None else below.work_branch
        title = None if below is None else below.title
        return TicketPlace(
            epic=self.epic.id,
            slug=ticket.slug,
            worktree=ticket.worktree,
            position=self.tickets.index(ticket) + 1,
            size=len(self.tickets),
            base=base,
            below=title,
            owns=ticket.owns,
        )

    def list_blockers(self, ticket: EpicTicket) -> tuple[str, ...]:
        beneath = (*self.list_lower(ticket)[-1:], *self.list_undone_lower(ticket)[-1:])
        named = sorted({*ticket.after, *(lower.slug for lower in beneath)})
        issues = (self.plans[slug].issue for slug in named)
        return tuple(issue for issue in issues if issue is not None)
