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
from red_thread_plans.epics.graph import GraphPolicy
from red_thread_plans.epics.sharing import SharingPolicy
from red_thread_plans.epics.util import describe_owned_fault, find_repeats
from red_thread_plans.errors import NoCasesError, UnknownCaseError
from red_thread_plans.fields import get_branch_problem, get_issue_problem, get_title_problem
from red_thread_plans.policy import SectionPolicy, drop_retired, find_alias

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from red_thread_core.lines import Line

    from red_thread_plans.domain import Frontmatter, Outline, Status
    from red_thread_plans.epics.domain import EpicDocument, EpicTicket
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


@dataclass(slots=True, kw_only=True, frozen=True)
class CitationPolicy:
    grounds: Grounds
    cases: Mapping[str, str]
    missing: Mapping[str, str]
    allows_retired: bool = False

    def list_problems(self, found: Iterable[PlanError | None]) -> Problems:
        problems = tuple(filter(None, found))
        return drop_retired(problems) if self.allows_retired else problems

    def find_checkable_ids(self, line: Line) -> tuple[str, ...]:
        cited = find_cited_finding_ids(line) if self.cases else ()
        return tuple(
            finding_id for finding_id in cited if find_alias(finding_id) not in self.missing
        )

    def get_line_issues(self, line: Line) -> Problems:
        found = (
            self.grounds.get_finding_id_problem(line.number, finding_id)
            for finding_id in self.find_checkable_ids(line)
        )
        return self.list_problems(found)

    def get_why_issues(self, ticket: EpicTicket) -> Problems:
        if not find_cited_finding_ids(ticket.why):
            return (GroundlessTicketError(ticket=ticket),)

        found = (
            self.grounds.get_resting_problem(ticket.line, finding_id)
            for finding_id in self.find_checkable_ids(ticket.why)
        )
        return self.list_problems(found)

    def get_ticket_issues(self, ticket: EpicTicket) -> Problems:
        return (*self.get_why_issues(ticket), *self.get_line_issues(ticket.delivers))


@dataclass(slots=True, kw_only=True, frozen=True)
class EpicPolicy:
    document: EpicDocument
    grounds: Grounds
    outline: Outline
    missing: Mapping[str, str] = field(default_factory=dict)
    plans: Mapping[str, Frontmatter] = field(default_factory=dict)
    unclaimed: tuple[str, ...] = ()
    allows_retired: bool = False

    def create_citations(self, status: Status | None) -> CitationPolicy:
        return CitationPolicy(
            grounds=self.grounds,
            cases=self.document.frontmatter.cases,
            missing=self.missing,
            allows_retired=self.allows_retired or status == 'done',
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
        epic = self.document.frontmatter.id
        return (
            *(DuplicateNameError(field='slug', name=slug) for slug in slugs),
            *(DuplicateNameError(field='plan', name=plan) for plan in plans),
            *(UnclaimedPlanError(plan=plan, epic=epic) for plan in self.unclaimed),
        )

    def get_ticket_issues(self, ticket: EpicTicket) -> Problems:
        epic = self.document.frontmatter.id
        plan = self.plans.get(ticket.slug)
        return TicketPolicy(ticket=ticket, epic=epic, plan=plan).get_ticket_issues()

    def get_grounds_issues(self, ticket: EpicTicket) -> Problems:
        plan = self.plans.get(ticket.slug)
        status = None if plan is None else plan.status
        return self.create_citations(status).get_ticket_issues(ticket)

    def get_prose_issues(self) -> Problems:
        citations = self.create_citations(self.document.frontmatter.status)
        return tuple(chain.from_iterable(map(citations.get_line_issues, self.document.prose)))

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
        return (
            *self.get_frontmatter_issues(),
            *SectionPolicy(sections=document.sections, outline=self.outline).get_section_issues(),
            *self.get_prose_issues(),
            *self.list_shape_issues(),
            *self.list_tickets_issues(),
            *SharingPolicy(document=document, plans=self.plans).get_sharing_issues(),
            *GraphPolicy(tickets=document.live, unread=document.unread_slugs).get_graph_issues(),
        )
