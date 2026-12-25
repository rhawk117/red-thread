"""What an issue still differs in, whether its work has landed, and whether a body may be sent."""

from dataclasses import dataclass, field
from operator import attrgetter
from typing import TYPE_CHECKING

from red_thread_casefile.lenses import count_lines

from red_thread_plans.issues.commands import write_landing, write_parent_flags
from red_thread_plans.issues.domain import Report, Step
from red_thread_plans.issues.errors import (
    IssueOverBudgetError,
    TicketOfEpicError,
    UnacceptedPlanError,
)
from red_thread_plans.issues.signature import is_as_written, settle_text

if TYPE_CHECKING:
    from collections.abc import Mapping

    from red_thread_plans.domain import Frontmatter
    from red_thread_plans.issues.domain import IssueDraft, PullRequest, TrackedIssue

type Flags = tuple[str, ...]


def get_standing_problem(
    frontmatter: Frontmatter,
) -> TicketOfEpicError | UnacceptedPlanError | None:
    if frontmatter.epic is not None:
        return TicketOfEpicError(epic=frontmatter.epic)

    if frontmatter.status == 'draft':
        return UnacceptedPlanError(label=f'plan {frontmatter.id}')

    return None


@dataclass(slots=True, kw_only=True, frozen=True)
class BodyPolicy:
    label: str
    body: str
    budget: int

    def get_budget_problem(self) -> IssueOverBudgetError | None:
        lines = count_lines(self.body)
        if lines > self.budget:
            return IssueOverBudgetError(label=self.label, lines=lines, budget=self.budget)

        return None


@dataclass(slots=True, kw_only=True, frozen=True)
class SyncPolicy:
    draft: IssueDraft
    tracked: TrackedIssue
    siblings: frozenset[str] = frozenset()

    @property
    def title_flags(self) -> Flags:
        if self.tracked.title == self.draft.title:
            return ()
        return ('--title', self.draft.title)

    @property
    def body_flags(self) -> Flags:
        if settle_text(self.tracked.body) == settle_text(self.draft.body):
            return ()
        return ('--body-file', str(self.draft.body_file))

    @property
    def parent_flags(self) -> Flags:
        parent = self.tracked.parent
        if parent is not None and parent.url == self.draft.parent:
            return ()
        return write_parent_flags(self.draft)

    @property
    def dependency_flags(self) -> Flags:
        wanted = frozenset(self.draft.blocked_by)
        linked = self.tracked.blocked_by.urls
        added = sorted(wanted - linked)
        removed = sorted((linked & self.siblings) - wanted)
        adding = ('--add-blocked-by', ','.join(added)) if added else ()
        removing = ('--remove-blocked-by', ','.join(removed)) if removed else ()
        return (*adding, *removing)

    @property
    def changes(self) -> dict[str, Flags]:
        flags = {
            'title': self.title_flags,
            'body': self.body_flags,
            'parent': self.parent_flags,
            'dependencies': self.dependency_flags,
        }
        return {name: held for name, held in flags.items() if held}

    @property
    def edit(self) -> Step | None:
        changes = self.changes
        if not changes:
            return None
        flags = (flag for held in changes.values() for flag in held)
        return Step(
            purpose=f'edit the issue of {self.draft.label}: its {", ".join(changes)} changed',
            command=('gh', 'issue', 'edit', self.tracked.url, *flags),
        )

    @property
    def overwritten(self) -> str | None:
        if not self.body_flags or is_as_written(self.tracked.body):
            return None
        return (
            f'someone edited the body of {self.tracked.url} on GitHub after it was published. Show'
            ' the owner what the edit above replaces before it runs.'
        )

    @property
    def report(self) -> Report:
        url, label = self.tracked.url, self.draft.label
        if url != self.draft.url:
            moved = f'the issue of {label} has moved to {url}: write that as issue in'
            return Report(notes=(f'{moved} {self.draft.record}, then run publish again.',))

        if self.tracked.is_closed:
            closed = f'{url} is closed, but {label} is not done. Run close if its work has landed'
            return Report(notes=(f'{closed}. If not, ask the owner whether to reopen it.',))

        steps = filter(None, (self.edit,))
        return Report(steps=tuple(steps), notes=tuple(filter(None, (self.overwritten,))))


@dataclass(slots=True, kw_only=True, frozen=True)
class LandingPolicy:
    pulls: Mapping[str, tuple[PullRequest, ...]] = field(default_factory=dict)
    target: str | None = None

    def find_merged(self, branch: str) -> PullRequest | None:
        merged = (pull for pull in self.pulls.get(branch, ()) if pull.merged_at is not None)
        return max(merged, key=attrgetter('merged_at'), default=None)

    def get_base_problem(
        self, merged: PullRequest, passed: frozenset[str] = frozenset()
    ) -> str | None:
        base = merged.base_ref_name
        if self.target is None or base == self.target:
            return None

        carrier = None if base in passed else self.find_merged(base)
        if carrier is None or carrier.merged_at is None or merged.merged_at is None:
            return f'{merged.url} merged into {base}, which has not reached {self.target}'

        if carrier.merged_at < merged.merged_at:
            return f'{merged.url} merged into {base} after {base} itself had merged'

        return self.get_base_problem(carrier, passed | {base})

    def get_landing_problem(self, branch: str) -> str | None:
        pulls = self.pulls.get(branch, ())
        if not pulls:
            return f'no pull request comes from branch {branch}'

        pending = next((pull for pull in pulls if pull.state == 'OPEN'), None)
        if pending is not None:
            return f'{pending.url} is still open'

        merged = self.find_merged(branch)
        if merged is None:
            return f'{pulls[0].url} was closed without merging'

        return self.get_base_problem(merged)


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
            claimed = f', although {self.record} says done and {url} is open'
            return Report(waiting=(f'{self.label}: {problem}{claimed if self.is_done else ""}',))

        if self.is_done:
            return Report()

        question = f'Ask the owner whether {self.label} is finished or dropped'
        return Report(notes=(f'{url} is closed, but {problem}. {question}.',))

    @property
    def report(self) -> Report:
        merged = self.landing.find_merged(self.branch)
        problem = self.landing.get_landing_problem(self.branch)
        if merged is None or problem is not None:
            return self.report_unlanded(problem or f'nothing merged from {self.branch}')

        landed = f'{self.label} landed in {merged.url}: write status: done in {self.record}'
        step = write_landing(self.label, self.tracked.url, merged)
        return Report(
            steps=() if self.tracked.is_closed else (step,),
            notes=() if self.is_done else (landed,),
        )
