"""What makes an epic sound: readable tickets, each resting on live findings and on its plan."""

from dataclasses import dataclass, field
from itertools import chain
from typing import TYPE_CHECKING

from red_thread_plans.domain import find_cited_finding_ids
from red_thread_plans.epics.domain import SLUG
from red_thread_plans.epics.errors import (
    DuplicateNameError,
    GroundlessTicketError,
    InvalidOwnedPathError,
    InvalidSlugError,
    MissingOwnsError,
    NoTicketsError,
    StrayTicketTextError,
    TicketShapeError,
    UnclaimedPlanError,
    UnknownTicketPlanError,
    UnlinkedPlanError,
)
from red_thread_plans.epics.policy.graph import GraphPolicy
from red_thread_plans.epics.policy.sharing import SharingPolicy
from red_thread_plans.epics.util import describe_owned_fault, find_repeats
from red_thread_plans.errors import NoCasesError, UnknownCaseError
from red_thread_plans.fields import get_branch_problem, get_issue_problem, get_title_problem
from red_thread_plans.policy import CitationPolicy, SectionPolicy, allow_history

if TYPE_CHECKING:
    from collections.abc import Mapping

    from red_thread_plans.domain import Frontmatter, Outline
    from red_thread_plans.epics.domain import EpicDocument, EpicFrontmatter, EpicTicket
    from red_thread_plans.errors import PlanError
    from red_thread_plans.policy import Grounds, Problems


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


def get_why_issues(citations: CitationPolicy, ticket: EpicTicket) -> Problems:
    if not find_cited_finding_ids(ticket.why):
        return (GroundlessTicketError(ticket=ticket),)

    return citations.get_resting_issues(ticket.why)


@dataclass(slots=True, kw_only=True, frozen=True)
class EpicPolicy:
    document: EpicDocument
    grounds: Grounds
    outline: Outline
    missing: Mapping[str, str] = field(default_factory=dict)
    plans: Mapping[str, Frontmatter] = field(default_factory=dict)
    unclaimed: Mapping[str, Frontmatter] = field(default_factory=dict)
    allows_retired: bool = False

    @property
    def finished(self) -> frozenset[str]:
        return frozenset(slug for slug, plan in self.plans.items() if plan.is_done)

    def create_citations(self, record: Frontmatter | EpicFrontmatter | None) -> CitationPolicy:
        is_done = record is not None and record.is_done
        return CitationPolicy(
            grounds=self.grounds,
            cases=self.document.frontmatter.cases,
            missing=self.missing,
            allows_retired=self.allows_retired or is_done,
        )

    def get_frontmatter_issues(self) -> Problems:
        frontmatter = self.document.frontmatter
        unknown = (
            UnknownCaseError(alias=alias, case_id=case_id)
            for alias, case_id in self.missing.items()
        )
        found = (
            get_title_problem(frontmatter.title),
            None if frontmatter.cases else NoCasesError(),
            *unknown,
            get_branch_problem('base', frontmatter.base),
            get_issue_problem(frontmatter.issue),
        )
        return tuple(filter(None, found))

    def get_name_issues(self) -> Problems:
        tickets = self.document.tickets
        slugs = find_repeats(ticket.slug for ticket in tickets)
        plans = find_repeats(ticket.plan for ticket in tickets if ticket.plan is not None)
        unclaimed = self.unclaimed.items()
        return (
            *(DuplicateNameError(field='slug', name=slug) for slug in slugs),
            *(DuplicateNameError(field='plan', name=plan) for plan in plans),
            *(UnclaimedPlanError(plan=plan_id, record=plan) for plan_id, plan in unclaimed),
        )

    def get_ticket_issues(self, ticket: EpicTicket) -> Problems:
        epic = self.document.frontmatter.id
        plan = self.plans.get(ticket.slug)
        return TicketPolicy(ticket=ticket, epic=epic, plan=plan).get_ticket_issues()

    def get_grounds_issues(self, ticket: EpicTicket) -> Problems:
        citations = self.create_citations(self.plans.get(ticket.slug))
        return (*get_why_issues(citations, ticket), *citations.get_line_issues(ticket.delivers))

    def get_prose_issues(self) -> Problems:
        citations = self.create_citations(self.document.frontmatter)
        found = chain.from_iterable(map(citations.get_line_issues, self.document.prose))
        return allow_history(found, self.document.sections)

    def list_shape_issues(self) -> Problems:
        document = self.document
        stray = (
            () if document.stray is None else (StrayTicketTextError(line=document.stray.number),)
        )
        if not (document.tickets or document.faults or stray):
            return (NoTicketsError(),)

        return (*stray, *(TicketShapeError(fault=fault) for fault in document.faults))

    def list_tickets_issues(self) -> tuple[PlanError, ...]:
        tickets = chain.from_iterable(map(self.get_ticket_issues, self.document.tickets))
        grounds = chain.from_iterable(map(self.get_grounds_issues, self.document.live))
        return (*self.get_name_issues(), *tickets, *grounds)

    def get_epic_issues(self) -> Problems:
        document = self.document
        graph = GraphPolicy(
            tickets=document.live, unread=document.unread_slugs, finished=self.finished
        )
        return (
            *self.get_frontmatter_issues(),
            *SectionPolicy(sections=document.sections, outline=self.outline).get_section_issues(),
            *self.get_prose_issues(),
            *self.list_shape_issues(),
            *self.list_tickets_issues(),
            *SharingPolicy(document=document, plans=self.plans).get_sharing_issues(),
            *graph.get_graph_issues(),
        )
