"""Whose work a commit is: a stacked branch also holds the commits of the tickets around it."""

from dataclasses import dataclass
from datetime import UTC
from functools import reduce
from itertools import chain
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

    from red_thread_plans.epics.domain import EpicTicket
    from red_thread_plans.epics.policy import WorktreeStack
    from red_thread_plans.issues.domain import PullRequest
    from red_thread_plans.issues.policy import LandingPolicy
    from red_thread_plans.progress.domain import Commit

type Commits = tuple[Commit, ...]


def find_merge(held: Commits, pull: PullRequest) -> Commit | None:
    if pull.merge_commit is None:
        return None
    return next((commit for commit in held if commit.sha == pull.merge_commit.oid), None)


def leave_out_merged(held: Commits, pull: PullRequest) -> Commits:
    merge = find_merge(held, pull)
    dates = frozenset(commit.authored_date for commit in pull.commits)
    if merge is None or merge.authored_at in dates:
        return tuple(commit for commit in held if commit.authored_at not in dates)

    brought = frozenset((merge.sha, *(commit.oid for commit in pull.commits)))
    return tuple(commit for commit in held if commit.sha not in brought)


@dataclass(slots=True, kw_only=True, frozen=True)
class CommitPolicy:
    stack: WorktreeStack
    landing: LandingPolicy
    copies: Mapping[str, tuple[Commits, ...]]

    def find_branch(self, ticket: EpicTicket) -> str | None:
        plan = self.stack.plans.get(ticket.slug)
        return None if plan is None else plan.work_branch

    def list_merged_into(self, ticket: EpicTicket) -> tuple[PullRequest, ...]:
        target = self.find_branch(ticket)
        branches = filter(None, map(self.find_branch, self.stack.list_upper(ticket)))
        pulls = chain.from_iterable(map(self.landing.list_own, branches))
        return tuple(
            pull for pull in pulls if pull.merged_at is not None and pull.base_ref_name == target
        )

    def list_held(self, ticket: EpicTicket) -> Commits:
        merged = self.list_merged_into(ticket)
        copies = self.copies.get(ticket.slug, ())
        return tuple(chain.from_iterable(reduce(leave_out_merged, merged, copy) for copy in copies))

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
