"""What makes an epic sound: readable tickets, each resting on live findings and on its plan."""

from dataclasses import dataclass, field
from itertools import chain
from typing import TYPE_CHECKING

from red_thread_plans.domain import find_state
from red_thread_plans.epics.errors import (
    DuplicateNameError,
    NoTicketsError,
    StrayTicketTextError,
    TicketShapeError,
)
from red_thread_plans.epics.policy.graph import GraphPolicy
from red_thread_plans.epics.policy.links import LinkPolicy
from red_thread_plans.epics.policy.sharing import SharingPolicy
from red_thread_plans.epics.policy.tickets import TicketPolicy, TicketTextPolicy
from red_thread_plans.epics.util import find_repeats
from red_thread_plans.fields import (
    get_branch_problem,
    get_id_problem,
    get_issue_problem,
    get_title_problem,
)
from red_thread_plans.policy import (
    CasesPolicy,
    CitationPolicy,
    SectionPolicy,
    allow_history,
)

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from red_thread_plans.domain import Frontmatter, Outline
    from red_thread_plans.epics.domain import EpicDocument, EpicTicket
    from red_thread_plans.errors import PlanError
    from red_thread_plans.policy import Grounds, Problems


@dataclass(slots=True, kw_only=True, frozen=True)
class EpicPolicy:
    path: Path
    document: EpicDocument
    grounds: Grounds
    outline: Outline
    missing: Mapping[str, str] = field(default_factory=dict)
    traced: Mapping[str, str] = field(default_factory=dict)
    plans: Mapping[str, Frontmatter] = field(default_factory=dict)
    unclaimed: Mapping[str, Frontmatter] = field(default_factory=dict)
    allows_retired: bool = False

    @property
    def finished(self) -> frozenset[str]:
        return frozenset(slug for slug, plan in self.plans.items() if plan.is_done)

    def create_citations(self, *, is_settled: bool) -> CitationPolicy:
        return CitationPolicy(
            grounds=self.grounds,
            cases=self.document.frontmatter.cases,
            missing=self.missing,
            allows_retired=self.allows_retired or is_settled,
        )

    def get_frontmatter_issues(self) -> Problems:
        frontmatter = self.document.frontmatter
        cases = CasesPolicy(
            state=find_state(self.path),
            cases=frontmatter.cases,
            missing=self.missing,
            traced=self.traced,
        )
        found = (
            get_id_problem(frontmatter.id, self.path.parent.name),
            get_title_problem(frontmatter.title),
            *cases.get_case_issues(),
            get_branch_problem('base', frontmatter.base),
            get_issue_problem(frontmatter.issue),
        )
        return tuple(filter(None, found))

    def get_name_issues(self) -> Problems:
        tickets = self.document.tickets
        slugs = find_repeats(ticket.slug for ticket in tickets)
        plans = find_repeats(ticket.plan for ticket in tickets if ticket.plan is not None)
        return (
            *(DuplicateNameError(field='slug', name=slug) for slug in slugs),
            *(DuplicateNameError(field='plan', name=plan) for plan in plans),
        )

    def get_ticket_issues(self, ticket: EpicTicket) -> Problems:
        plan = self.plans.get(ticket.slug)
        return TicketPolicy(ticket=ticket, plan=plan).get_ticket_issues()

    def get_ticket_text_issues(self, ticket: EpicTicket) -> Problems:
        is_settled = ticket.dropped is not None or ticket.slug in self.finished
        citations = self.create_citations(is_settled=is_settled)
        return TicketTextPolicy(ticket=ticket, citations=citations).get_text_issues()

    def get_prose_issues(self) -> Problems:
        document = self.document
        citations = self.create_citations(is_settled=document.frontmatter.is_done)
        return allow_history(citations.get_text_issues(document.prose), document.sections)

    def list_shape_issues(self) -> Problems:
        document = self.document
        line = document.stray_ticket_line
        stray = () if line is None else (StrayTicketTextError(line=line.number),)
        if not (document.tickets or document.faults or stray):
            return (NoTicketsError(),)

        return (*stray, *(TicketShapeError(fault=fault) for fault in document.faults))

    def list_tickets_issues(self) -> tuple[PlanError, ...]:
        tickets = chain.from_iterable(map(self.get_ticket_issues, self.document.tickets))
        texts = chain.from_iterable(map(self.get_ticket_text_issues, self.document.tickets))
        links = LinkPolicy(
            home=self.path.parent.name,
            document=self.document,
            plans=self.plans,
            unclaimed=self.unclaimed,
        )
        return (*self.get_name_issues(), *tickets, *links.get_link_issues(), *texts)

    def get_epic_issues(self) -> Problems:
        document = self.document
        headed = SectionPolicy(
            sections=document.sections, outline=self.outline, stray=document.stray
        )
        graph = GraphPolicy(
            tickets=document.live, unread=document.unread_slugs, finished=self.finished
        )
        return (
            *self.get_frontmatter_issues(),
            *headed.get_section_issues(),
            *self.get_prose_issues(),
            *self.list_shape_issues(),
            *self.list_tickets_issues(),
            *SharingPolicy(document=document, plans=self.plans).get_sharing_issues(),
            *graph.get_graph_issues(),
        )
