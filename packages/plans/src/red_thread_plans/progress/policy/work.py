"""The work of one ticket: its pull request, its own commits and the ticket it is built upon."""

from dataclasses import dataclass
from datetime import UTC
from itertools import chain
from typing import TYPE_CHECKING

from red_thread_core.dto import DTO

from red_thread_plans.domain import Frontmatter
from red_thread_plans.epics.domain import EpicTicket
from red_thread_plans.issues.domain import PullRequest
from red_thread_plans.issues.policy import sort_merged
from red_thread_plans.progress.domain import TicketEvidence

if TYPE_CHECKING:
    from datetime import date, datetime

    from red_thread_plans.epics.policy import WorktreeStack
    from red_thread_plans.issues.policy import LandingPolicy


def is_given_up_before(pull: PullRequest, created: date) -> bool:
    if pull.state != 'CLOSED' or pull.closed_at is None:
        return False
    return pull.closed_at.astimezone(UTC).date() < created


def list_current_pulls(landing: LandingPolicy, plan: Frontmatter) -> tuple[PullRequest, ...]:
    own = landing.list_own(plan.work_branch)
    return tuple(pull for pull in own if not is_given_up_before(pull, plan.created))


def has_work_since(pull: PullRequest, evidence: TicketEvidence) -> bool:
    if pull.state != 'CLOSED' or pull.closed_at is None:
        return False

    handed_out = (event.at for event in evidence.briefs.events if event.event == 'handed_out')
    authored = (commit.authored_at for commit in evidence.commits)
    return any(at > pull.closed_at for at in chain(handed_out, authored))


class TicketWork(DTO, frozen=True, kw_only=True, gc=False):
    ticket: EpicTicket
    plan: Frontmatter | None = None
    pull: PullRequest | None = None
    evidence: TicketEvidence = TicketEvidence()
    has_landed: bool = False
    waits_for: str | None = None

    @property
    def started_at(self) -> datetime | None:
        handed_out = (event.at for event in self.evidence.briefs.events)
        authored = (commit.authored_at for commit in self.evidence.commits)
        return min((*handed_out, *authored), default=None)


@dataclass(slots=True, kw_only=True, frozen=True)
class WorkFinder:
    stack: WorktreeStack
    landing: LandingPolicy

    def find_pull(self, ticket: EpicTicket) -> PullRequest | None:
        plan = self.stack.plans.get(ticket.slug)
        if plan is None:
            return None

        branch = plan.work_branch
        current = list_current_pulls(self.landing, plan)
        unsettled = self.landing.list_unsettled(branch)
        opened = (pull for pull in unsettled if pull.state == 'OPEN')
        landed = filter(None, (self.landing.find_landed(branch),))
        return next(chain(opened, landed, sort_merged(current), current), None)

    def has_work_to_build_on(self, ticket: EpicTicket) -> bool:
        plan, pull = self.stack.plans.get(ticket.slug), self.find_pull(ticket)
        if self.stack.is_done(ticket) or (pull is not None and pull.state == 'OPEN'):
            return True
        return plan is not None and self.landing.get_landing_problem(plan.work_branch) is None

    def find_blocker(self, ticket: EpicTicket) -> str | None:
        beneath = self.stack.list_lower(ticket)[-1:]
        unbuilt = (lower for lower in beneath if not self.has_work_to_build_on(lower))
        return next((lower.slug for lower in unbuilt), None)

    def find(self, ticket: EpicTicket, evidence: TicketEvidence) -> TicketWork:
        plan = self.stack.plans.get(ticket.slug)
        if plan is None:
            return TicketWork(ticket=ticket)

        pull = self.find_pull(ticket)
        return TicketWork(
            ticket=ticket,
            plan=plan,
            pull=None if pull is None or has_work_since(pull, evidence) else pull,
            evidence=evidence,
            has_landed=self.landing.get_landing_problem(plan.work_branch) is None,
            waits_for=self.find_blocker(ticket),
        )
