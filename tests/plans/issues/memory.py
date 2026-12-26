"""An issue tracker held in memory: what GitHub answers, and what the publisher asked it."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from red_thread_plans.issues.errors import GhFailedError

if TYPE_CHECKING:
    from red_thread_plans.issues.domain import PullRequest, TrackedIssue


@dataclass(slots=True, kw_only=True, frozen=True)
class MemoryIssueTracker:
    issues: dict[str, TrackedIssue] = field(default_factory=dict)
    pulls: dict[str, tuple[PullRequest, ...]] = field(default_factory=dict)
    default_branch: str = 'main'
    asked: list[str] = field(default_factory=list)

    def find_issue(self, url: str) -> TrackedIssue:
        self.asked.append(url)
        if url not in self.issues:
            raise GhFailedError(command=f'gh issue view {url}', reason='not found')
        return self.issues[url]

    def list_pulls(self, branch: str) -> tuple[PullRequest, ...]:
        self.asked.append(branch)
        return self.pulls.get(branch, ())

    def get_default_branch(self) -> str:
        return self.default_branch
