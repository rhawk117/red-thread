"""The work on an epic held in memory: commits, briefs, the last snapshot and a scripted wait."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from red_thread_core.redaction import create_secret_patterns
from red_thread_plans.progress.domain import BriefRecord
from red_thread_plans.progress.services import EpicMonitor, ProgressReader

from tests.casefile.ledger.memory import MemoryPageStore
from tests.core.timekeeping.clock import FixedClock
from tests.plans.progress.builders import NOW

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from red_thread_plans.issues.domain import PullRequest, TrackedIssue
    from red_thread_plans.progress.domain import Commit, Snapshot

    from tests.plans.epics.memory import MemoryEpic
    from tests.plans.issues.memory import MemoryIssueTracker

type Commits = dict[str, tuple[Commit, ...]]


@dataclass(slots=True, kw_only=True, frozen=True)
class MemoryWorkTracker:
    issues: MemoryIssueTracker
    pushed: Commits = field(default_factory=dict)
    compared: list[str] = field(default_factory=list)

    def find_issue(self, url: str) -> TrackedIssue:
        return self.issues.find_issue(url)

    def list_pulls(self, branch: str) -> tuple[PullRequest, ...]:
        return self.issues.list_pulls(branch)

    def list_branches(self) -> frozenset[str]:
        return frozenset(self.pushed)

    def list_commits(self, base: str, branch: str) -> tuple[Commit, ...]:
        self.compared.append(f'{base}...{branch}')
        return self.pushed[branch]


@dataclass(slots=True, kw_only=True, frozen=True)
class MemoryCommitLog:
    branches: Commits = field(default_factory=dict)

    def list_commits(self, base: str, branch: str) -> tuple[Commit, ...]:
        assert base != branch
        return self.branches.get(branch, ())


@dataclass(slots=True, kw_only=True, frozen=True)
class MemoryBriefRecords:
    records: dict[str, BriefRecord] = field(default_factory=dict)

    def read(self, plan_id: str) -> BriefRecord:
        return self.records.get(plan_id, BriefRecord())


@dataclass(slots=True, kw_only=True, frozen=True)
class MemorySnapshotStore:
    snapshots: list[Snapshot] = field(default_factory=list)

    def read(self) -> Snapshot | None:
        return self.snapshots[-1] if self.snapshots else None

    def write(self, snapshot: Snapshot) -> None:
        self.snapshots.append(snapshot)


@dataclass(slots=True, kw_only=True, frozen=True)
class ScriptedPause:
    happenings: Iterator[Callable[[], object]]
    waited: list[float] = field(default_factory=list)

    def wait(self, seconds: float) -> None:
        self.waited.append(seconds)
        happen = next(self.happenings, None)
        assert happen is not None, f'the watch went on after {len(self.waited)} waits'
        happen()


@dataclass(slots=True, kw_only=True, frozen=True)
class MemoryNotices:
    warnings: list[str] = field(default_factory=list)

    def warn(self, text: str) -> None:
        self.warnings.append(text)


@dataclass(slots=True, kw_only=True, frozen=True)
class MemoryProgress:
    epic: MemoryEpic
    commits: MemoryCommitLog = field(default_factory=MemoryCommitLog)
    briefs: MemoryBriefRecords = field(default_factory=MemoryBriefRecords)
    pushed: Commits = field(default_factory=dict)
    compared: list[str] = field(default_factory=list)
    pages: MemoryPageStore = field(default_factory=MemoryPageStore)
    snapshots: MemorySnapshotStore = field(default_factory=MemorySnapshotStore)
    notices: MemoryNotices = field(default_factory=MemoryNotices)

    @property
    def reader(self) -> ProgressReader:
        tracker = MemoryWorkTracker(
            issues=self.epic.tracker, pushed=self.pushed, compared=self.compared
        )
        return ProgressReader(
            planner=self.epic.planner,
            tracker=tracker,
            commits=self.commits,
            briefs=self.briefs,
            patterns=create_secret_patterns(),
            clock=FixedClock(moment=NOW),
        )

    def open_monitor(self, pause: ScriptedPause) -> EpicMonitor:
        return EpicMonitor(
            reader=self.reader,
            pages=self.pages,
            snapshots=self.snapshots,
            pause=pause,
            notices=self.notices,
        )
