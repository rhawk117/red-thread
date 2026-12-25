"""Whether a branch's work has reached the branch it is for, and the close that waits for it."""

from dataclasses import dataclass, field
from datetime import UTC
from operator import attrgetter
from typing import TYPE_CHECKING

from red_thread_plans.issues.commands import write_landing
from red_thread_plans.issues.domain import Report

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from datetime import date

    from red_thread_plans.issues.domain import PullRequest, TrackedIssue

type Pulls = tuple[PullRequest, ...]


def sort_merged(pulls: Iterable[PullRequest]) -> Pulls:
    merged = (pull for pull in pulls if pull.merged_at is not None)
    return tuple(sorted(merged, key=attrgetter('merged_at'), reverse=True))


def is_merged_before(first: PullRequest, second: PullRequest) -> bool:
    if first.merged_at is None or second.merged_at is None:
        return False
    return first.merged_at < second.merged_at


@dataclass(slots=True, kw_only=True, frozen=True)
class LandingPolicy:
    target: str
    pulls: Mapping[str, Pulls] = field(default_factory=dict)
    created: Mapping[str, date] = field(default_factory=dict)

    def is_older(self, branch: str, pull: PullRequest) -> bool:
        created = self.created.get(branch)
        if created is None or pull.merged_at is None:
            return False
        return pull.merged_at.astimezone(UTC).date() < created

    def list_own(self, branch: str) -> Pulls:
        local = (pull for pull in self.pulls.get(branch, ()) if not pull.is_cross_repository)
        return tuple(pull for pull in local if not self.is_older(branch, pull))

    def get_base_problem(
        self, merged: PullRequest, passed: frozenset[str] = frozenset()
    ) -> str | None:
        base = merged.base_ref_name
        if base == self.target:
            return None

        carriers = () if base in passed else sort_merged(self.list_own(base))
        if not carriers:
            return f'{merged.url} merged into {base}, which has not reached {self.target}'

        later = (carrier for carrier in carriers if not is_merged_before(carrier, merged))
        problems = [self.get_base_problem(carrier, passed | {base}) for carrier in later]
        if not problems:
            return f'{merged.url} merged into {base} after {base} itself had merged'

        return None if None in problems else problems[0]

    def find_landed(self, branch: str) -> PullRequest | None:
        merged = sort_merged(self.list_own(branch))
        return next((pull for pull in merged if self.get_base_problem(pull) is None), None)

    def is_awaited(self, pull: PullRequest) -> bool:
        return pull.base_ref_name == self.target or pull.base_ref_name in self.created

    def list_unsettled(self, branch: str) -> Pulls:
        own = self.list_own(branch)
        landed = self.find_landed(branch)
        if landed is None:
            return own

        awaited = filter(self.is_awaited, own)
        return tuple(
            pull for pull in awaited if pull.merged_at is None or is_merged_before(landed, pull)
        )

    def explain_absence(self, branch: str) -> str:
        own = self.list_own(branch)
        if own:
            return f'{own[0].url} was closed without merging'

        held = self.pulls.get(branch, ())
        if not held:
            return f'no pull request comes from branch {branch}'

        recent = next((pull for pull in held if not self.is_older(branch, pull)), None)
        if recent is None:
            older = f'{held[0].url} merged from {branch} before the plan was written'
            return f'{older}, so it is other work'

        return (
            f'{recent.url} comes from a branch {branch} in a fork: ask the owner whether it is'
            ' this work'
        )

    def get_landing_problem(self, branch: str) -> str | None:
        unsettled = self.list_unsettled(branch)
        pending = next((pull for pull in unsettled if pull.state == 'OPEN'), None)
        if pending is not None:
            return f'{pending.url} is still open'

        merged = sort_merged(unsettled)
        if merged:
            return self.get_base_problem(merged[0])

        return None if self.find_landed(branch) is not None else self.explain_absence(branch)


@dataclass(slots=True, kw_only=True, frozen=True)
class ClosePolicy:
    label: str
    record: str
    branch: str
    tracked: TrackedIssue
    landing: LandingPolicy
    is_done: bool = False

    def report_unlanded(self, problem: str) -> Report:
        url = self.tracked.url
        if not self.tracked.is_closed:
            claim = f', although {self.record} says done and {url} is open'
            claimed = claim if self.is_done else ''
            return Report(waiting=(f'{self.label}: {problem}{claimed}',))

        if self.is_done:
            return Report()

        question = f'Ask the owner whether {self.label} is finished or dropped'
        return Report(notes=(f'{url} is closed, but {problem}. {question}.',))

    @property
    def report(self) -> Report:
        merged = self.landing.find_landed(self.branch)
        problem = self.landing.get_landing_problem(self.branch)
        if merged is None or problem is not None:
            return self.report_unlanded(problem or self.landing.explain_absence(self.branch))

        landed = f'{self.label} landed in {merged.url}: write status: done in {self.record}'
        step = write_landing(self.label, self.tracked.url, merged)
        steps = () if self.tracked.is_closed else (step,)
        notes = () if self.is_done else (landed,)
        return Report(steps=steps, notes=notes)
