"""The epic planner: starts an epic beside its cases, and checks it with its tickets' plans."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from red_thread_casefile.domain import CaseRecord, shorten_head
from red_thread_casefile.services.casefile import EXCLUDED
from red_thread_core.dto import DTO

from red_thread_plans.domain import Frontmatter, find_state
from red_thread_plans.epics.domain import EpicDocument, EpicFrontmatter
from red_thread_plans.epics.errors import (
    EpicRejectedError,
    EpicShapeError,
    TicketPlanError,
    UnknownTicketPlanError,
)
from red_thread_plans.epics.policy import EpicPolicy, WorktreeStack
from red_thread_plans.epics.schemas import read_epic, write_epic
from red_thread_plans.epics.util import cut_stacks
from red_thread_plans.errors import PlanError
from red_thread_plans.fields import get_branch_problem, get_title_problem
from red_thread_plans.policy import create_grounds
from red_thread_plans.services import (
    alias_cases,
    gather_records,
    get_case_problem,
    get_ledgers,
    trace_cases,
)

if TYPE_CHECKING:
    from datetime import date
    from pathlib import Path

    from red_thread_core.codec import Codec
    from red_thread_core.store import SourceTree
    from red_thread_core.timekeeping import Clock

    from red_thread_plans.domain import Outline
    from red_thread_plans.epics.domain import EpicOpening, EpicTicket
    from red_thread_plans.epics.store import TicketShelf
    from red_thread_plans.services import Planner, SoundPlan
    from red_thread_plans.store import CaseShelf, PlanRepository


class SoundEpic(DTO, frozen=True, kw_only=True, gc=False):
    document: EpicDocument
    records: dict[str, CaseRecord]
    plans: dict[str, Frontmatter]

    @property
    def undone_issues(self) -> frozenset[str]:
        undone = (plan.issue for plan in self.plans.values() if not plan.is_done)
        return frozenset(filter(None, undone))

    @property
    def branches(self) -> dict[str, date]:
        document = self.document
        live_last = (self.plans.get(ticket.slug) for ticket in (*document.dropped, *document.live))
        return {plan.work_branch: plan.created for plan in live_last if plan is not None}

    @property
    def stacks(self) -> tuple[WorktreeStack, ...]:
        epic = self.document.frontmatter
        return tuple(
            WorktreeStack(epic=epic, tickets=tickets, plans=self.plans)
            for tickets in cut_stacks(self.document.live).values()
        )

    @property
    def placed(self) -> tuple[tuple[WorktreeStack, EpicTicket], ...]:
        return tuple((stack, ticket) for stack in self.stacks for ticket in stack.tickets)


def read_frontmatter(planner: Planner | None) -> Frontmatter | None:
    try:
        return None if planner is None else planner.read().frontmatter
    except PlanError:
        return None


@dataclass(slots=True, kw_only=True, frozen=True)
class EpicPlanner:
    shelf: CaseShelf
    tickets: TicketShelf
    epic: PlanRepository
    tree: SourceTree
    clock: Clock
    outline: Outline
    codec: Codec

    def stamp(self, opening: EpicOpening) -> EpicFrontmatter:
        head = self.tree.get_head()
        short_head = None if head is None else shorten_head(head)
        return EpicFrontmatter(
            id=opening.id,
            title=opening.title,
            created=self.clock.now().date(),
            head=short_head,
            base=opening.base,
            cases=alias_cases(opening.case_ids),
        )

    def get_opening_problem(self, opening: EpicOpening) -> PlanError | None:
        return (
            get_title_problem(opening.title)
            or get_branch_problem('base', opening.base)
            or get_case_problem(self.shelf, opening.case_ids, find_state(self.epic.path))
        )

    def open(self, opening: EpicOpening) -> Path:
        if problem := self.get_opening_problem(opening):
            raise problem

        self.tree.exclude(EXCLUDED)
        return self.epic.create(write_epic(self.codec, self.stamp(opening), self.outline))

    def find_planner(self, ticket: EpicTicket) -> Planner | None:
        return None if ticket.plan is None else self.tickets.find(ticket.plan)

    def read_plan(self, ticket: EpicTicket) -> Frontmatter | None:
        planner = self.find_planner(ticket)
        if planner is None:
            return None

        try:
            return planner.read().frontmatter
        except PlanError as error:
            path = planner.plan.path
            raise TicketPlanError(ticket=ticket.slug, path=path, reason=str(error)) from error

    def try_plan(self, ticket: EpicTicket) -> SoundPlan | TicketPlanError | UnknownTicketPlanError:
        planner = self.find_planner(ticket)
        if planner is None:
            return UnknownTicketPlanError(ticket=ticket)

        try:
            return planner.load()
        except PlanError as error:
            return TicketPlanError(ticket=ticket.slug, path=planner.plan.path, reason=str(error))

    def load_plan(self, ticket: EpicTicket) -> SoundPlan:
        plan = self.try_plan(ticket)
        if isinstance(plan, PlanError):
            raise plan

        return plan

    def find_unclaimed(self, document: EpicDocument) -> dict[str, Frontmatter]:
        if not document.is_fully_read:
            return {}

        claimed = {ticket.plan for ticket in document.tickets}
        loose = (plan_id for plan_id in self.tickets.list_plan_ids() if plan_id not in claimed)
        read = ((plan_id, read_frontmatter(self.tickets.find(plan_id))) for plan_id in loose)
        epic_id = document.frontmatter.id
        return {
            plan_id: plan for plan_id, plan in read if plan is not None and plan.epic == epic_id
        }

    def load(self, *, allows_retired: bool = False) -> SoundEpic:
        document = read_epic(self.codec, self.epic.read())
        if isinstance(document, EpicShapeError):
            raise document

        cases = document.frontmatter.cases
        records = gather_records(self.shelf, cases)
        missing = {alias: case_id for alias, case_id in cases.items() if alias not in records}
        found = ((ticket.slug, self.read_plan(ticket)) for ticket in document.tickets)
        plans = {slug: plan for slug, plan in found if plan is not None}
        policy = EpicPolicy(
            path=self.epic.path,
            document=document,
            grounds=create_grounds(get_ledgers(records)),
            outline=self.outline,
            missing=missing,
            traced=trace_cases(self.shelf, missing),
            plans=plans,
            unclaimed=self.find_unclaimed(document),
            allows_retired=allows_retired,
        )
        if problems := policy.get_epic_issues():
            raise EpicRejectedError(problems=problems)

        return SoundEpic(document=document, records=records, plans=plans)

    def check(self) -> SoundEpic:
        epic = self.load()
        accepted = (
            ticket
            for ticket in epic.document.live
            if ticket.slug in epic.plans and epic.plans[ticket.slug].status == 'accepted'
        )
        tried = map(self.try_plan, accepted)
        if problems := tuple(plan for plan in tried if isinstance(plan, PlanError)):
            raise EpicRejectedError(problems=problems)

        return epic
