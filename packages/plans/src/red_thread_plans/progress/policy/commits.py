"""Whose work a commit is: a stacked branch also holds the commits of the tickets around it."""

from dataclasses import dataclass
from datetime import UTC
from itertools import chain
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping
    from datetime import datetime

    from red_thread_plans.epics.domain import EpicTicket
    from red_thread_plans.epics.policy import WorktreeStack
    from red_thread_plans.issues.policy import LandingPolicy
    from red_thread_plans.progress.domain import Commit

type Commits = tuple[Commit, ...]


@dataclass(slots=True, kw_only=True, frozen=True)
class CommitPolicy:
    stack: WorktreeStack
    landing: LandingPolicy
    commits: Mapping[str, Commits]

    def list_branches_below(self, ticket: EpicTicket) -> frozenset[str]:
        plans = (self.stack.plans.get(lower.slug) for lower in self.stack.list_lower(ticket))
        return frozenset(plan.work_branch for plan in plans if plan is not None)

    def list_times_merged_below(self, ticket: EpicTicket) -> frozenset[datetime]:
        plan = self.stack.plans.get(ticket.slug)
        if plan is None:
            return frozenset()

        below = self.list_branches_below(ticket)
        merged = (
            pull.commits
            for pull in self.landing.list_own(plan.work_branch)
            if pull.merged_at is not None and pull.base_ref_name in below
        )
        return frozenset(commit.authored_date for commit in chain.from_iterable(merged))

    def list_held(self, ticket: EpicTicket) -> Commits:
        upper = map(self.list_times_merged_below, self.stack.list_upper(ticket))
        taken_in = frozenset(chain.from_iterable(upper))
        held = self.commits.get(ticket.slug, ())
        return tuple(commit for commit in held if commit.authored_at not in taken_in)

    def list_own(self, ticket: EpicTicket) -> Commits:
        plan = self.stack.plans.get(ticket.slug)
        if plan is None:
            return ()

        lower = chain.from_iterable(map(self.list_held, self.stack.list_lower(ticket)))
        beneath = frozenset(commit.authored_at for commit in lower)
        return tuple(
            commit
            for commit in self.list_held(ticket)
            if commit.authored_at not in beneath
            and commit.authored_at.astimezone(UTC).date() >= plan.created
        )
