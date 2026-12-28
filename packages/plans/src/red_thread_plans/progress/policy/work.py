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
    from collections.abc import Mapping
    from datetime import datetime

    from red_thread_plans.epics.policy import WorktreeStack
    from red_thread_plans.issues.policy import LandingPolicy
    from red_thread_plans.progress.domain import Commit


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
    evidence: Mapping[str, TicketEvidence]

    def find_pull(self, ticket: EpicTicket) -> PullRequest | None:
        plan = self.stack.plans.get(ticket.slug)
        if plan is None:
            return None

        branch = plan.work_branch
        own = self.landing.list_own(branch)
        unsettled = self.landing.list_unsettled(branch)
        opened = (pull for pull in unsettled if pull.state == 'OPEN')
        landed = filter(None, (self.landing.find_landed(branch),))
        return next(chain(opened, landed, sort_merged(own), own), None)

    def list_lower_commits(self, ticket: EpicTicket) -> frozenset[str]:
        lower = (self.evidence.get(other.slug) for other in self.stack.list_lower(ticket))
        held = chain.from_iterable(other.commits for other in lower if other is not None)
        return frozenset(commit.sha for commit in held)

    def list_commits(self, ticket: EpicTicket, plan: Frontmatter) -> tuple[Commit, ...]:
        evidence = self.evidence.get(ticket.slug, TicketEvidence())
        lower = self.list_lower_commits(ticket)
        return tuple(
            commit
            for commit in evidence.commits
            if commit.sha not in lower and commit.authored_at.astimezone(UTC).date() >= plan.created
        )

    def has_work_to_build_on(self, ticket: EpicTicket) -> bool:
        pull = self.find_pull(ticket)
        return self.stack.is_done(ticket) or (pull is not None and pull.state != 'CLOSED')

    def find_blocker(self, ticket: EpicTicket) -> str | None:
        beneath = self.stack.list_lower(ticket)[-1:]
        unbuilt = (lower for lower in beneath if not self.has_work_to_build_on(lower))
        return next((lower.slug for lower in unbuilt), None)

    def find(self, ticket: EpicTicket) -> TicketWork:
        plan = self.stack.plans.get(ticket.slug)
        if plan is None:
            return TicketWork(ticket=ticket)

        evidence = self.evidence.get(ticket.slug, TicketEvidence())
        return TicketWork(
            ticket=ticket,
            plan=plan,
            pull=self.find_pull(ticket),
            evidence=evidence.replace_with(commits=self.list_commits(ticket, plan)),
            has_landed=self.landing.get_landing_problem(plan.work_branch) is None,
            waits_for=self.find_blocker(ticket),
        )
