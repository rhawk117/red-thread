"""What makes one ticket sound: its names and paths, its plan, and the findings it rests on."""

from dataclasses import dataclass
from itertools import chain
from typing import TYPE_CHECKING

from red_thread_plans.domain import find_cited_finding_ids
from red_thread_plans.epics.domain import SLUG
from red_thread_plans.epics.errors import (
    GroundlessTicketError,
    InvalidOwnedPathError,
    InvalidSlugError,
    MissingOwnsError,
    UnknownTicketPlanError,
    UnlinkedPlanError,
)
from red_thread_plans.epics.util import describe_owned_fault

if TYPE_CHECKING:
    from red_thread_plans.domain import Frontmatter
    from red_thread_plans.epics.domain import EpicTicket
    from red_thread_plans.policy import CitationPolicy, Problems


@dataclass(slots=True, kw_only=True, frozen=True)
class TicketPolicy:
    ticket: EpicTicket
    epic: str
    plan: Frontmatter | None = None

    def get_slug_problem(self) -> InvalidSlugError | None:
        named = {'ticket': self.ticket.slug, 'worktree': self.ticket.worktree}
        wrong = (field for field, slug in named.items() if not SLUG.fullmatch(slug))
        field = next(wrong, None)
        if field is None:
            return None
        return InvalidSlugError(line=self.ticket.line, field=field, slug=named[field])

    def get_owned_problem(self) -> MissingOwnsError | InvalidOwnedPathError | None:
        if not self.ticket.owns:
            return MissingOwnsError(ticket=self.ticket)

        faults = ((owned, describe_owned_fault(owned)) for owned in self.ticket.owns)
        return next(
            (
                InvalidOwnedPathError(ticket=self.ticket, owned=owned, reason=reason)
                for owned, reason in faults
                if reason is not None
            ),
            None,
        )

    def get_plan_problem(self) -> UnknownTicketPlanError | UnlinkedPlanError | None:
        if self.ticket.plan is None:
            return None

        if self.plan is None:
            return UnknownTicketPlanError(ticket=self.ticket)

        if self.plan.epic != self.epic:
            return UnlinkedPlanError(ticket=self.ticket, epic=self.epic)

        return None

    def get_ticket_issues(self) -> Problems:
        found = (self.get_slug_problem(), self.get_owned_problem(), self.get_plan_problem())
        return tuple(filter(None, found))


@dataclass(slots=True, kw_only=True, frozen=True)
class TicketTextPolicy:
    ticket: EpicTicket
    citations: CitationPolicy

    def get_live_issues(self) -> Problems:
        ticket = self.ticket
        cited = find_cited_finding_ids(ticket.why)
        return (
            *(() if cited else (GroundlessTicketError(ticket=ticket),)),
            *self.citations.get_promise_issues((ticket.why,)),
            *self.citations.get_text_issues((ticket.delivers,)),
        )

    def get_dropped_issues(self) -> Problems:
        found = (self.citations.get_text_issues((line,)) for line in self.ticket.lines)
        return tuple(chain.from_iterable(found))

    def get_text_issues(self) -> Problems:
        return self.get_live_issues() if self.ticket.dropped is None else self.get_dropped_issues()
