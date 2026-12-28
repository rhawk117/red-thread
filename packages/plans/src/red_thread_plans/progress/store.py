"""Where progress is read: GitHub through gh, commits through git, and the briefs' own logs."""

from dataclasses import dataclass, field
from itertools import chain
from operator import attrgetter
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, runtime_checkable
from urllib.parse import quote

from red_thread_casefile.domain import STATE_DIRECTORY
from red_thread_core.codec import create_json_codec
from red_thread_core.errors import MalformedDocumentError
from red_thread_core.store import guard_access

from red_thread_plans.briefs.domain import Brief, count_task
from red_thread_plans.briefs.schemas import read_brief
from red_thread_plans.briefs.store import DirectoryBriefShelf
from red_thread_plans.issues.store import PullList
from red_thread_plans.progress.domain import EVENT_FILE, SNAPSHOT_FILE, BriefRecord, Snapshot
from red_thread_plans.progress.schemas import (
    HEADS,
    LOG_FORMAT,
    Comparison,
    GitRef,
    create_compared_commit,
    read_commit_log,
    read_events,
)

if TYPE_CHECKING:
    from red_thread_core.codec import Codec
    from red_thread_core.store import PageStore

    from red_thread_plans.issues.domain import PullRequest, TrackedIssue
    from red_thread_plans.issues.store import GhIssueTracker
    from red_thread_plans.progress.domain import BriefEvent, Commit

PULL_FIELDS = (
    'url,state,baseRefName,createdAt,closedAt,mergedAt,mergeCommit,isDraft,'
    'isCrossRepository,commits'
)
REPOSITORY = 'repos/{owner}/{repo}'
REMOTES = 'refs/remotes/'
WORKTREE = 'worktree '


@runtime_checkable
class WorkTracker(PullList, Protocol):
    def find_issue(self, url: str) -> TrackedIssue: ...

    def list_branches(self) -> frozenset[str]: ...

    def list_commits(self, base: str, branch: str) -> tuple[Commit, ...]: ...


@runtime_checkable
class CommitLog(Protocol):
    def list_commits(self, base: str, branch: str) -> tuple[Commit, ...]: ...


@runtime_checkable
class BriefRecords(Protocol):
    def read(self, plan_id: str) -> BriefRecord: ...


@runtime_checkable
class SnapshotStore(Protocol):
    def read(self) -> Snapshot | None: ...

    def write(self, snapshot: Snapshot) -> None: ...


@runtime_checkable
class GitRunner(Protocol):
    def run_git(self, *arguments: str) -> str | None: ...


def quote_branch(name: str) -> str:
    return quote(name, safe='')


@dataclass(slots=True, kw_only=True, frozen=True)
class GhWorkTracker:
    issues: GhIssueTracker

    def find_issue(self, url: str) -> TrackedIssue:
        return self.issues.find_issue(url)

    def list_pulls(self, branch: str) -> tuple[PullRequest, ...]:
        return self.issues.list_pulls(branch)

    def list_branches(self) -> frozenset[str]:
        path = f'{REPOSITORY}/git/matching-refs/heads/'
        refs = self.issues.read(tuple[GitRef, ...], 'api', path)
        return frozenset(ref.branch for ref in refs)

    def list_commits(self, base: str, branch: str) -> tuple[Commit, ...]:
        path = f'{REPOSITORY}/compare/{quote_branch(base)}...{quote_branch(branch)}'
        compared = self.issues.read(Comparison, 'api', path)
        return tuple(map(create_compared_commit, compared.commits))


@dataclass(slots=True, kw_only=True, frozen=True)
class GitCommitLog:
    git: GitRunner

    def list_copies(self, base: str) -> tuple[str, ...]:
        remotes = (self.git.run_git('remote') or '').splitlines()
        return (f'{HEADS}{base}', *(f'{REMOTES}{remote}/{base}' for remote in remotes))

    def list_commits(self, base: str, branch: str) -> tuple[Commit, ...]:
        shown = ('log', '--ignore-missing', f'--format={LOG_FORMAT}')
        logged = self.git.run_git(*shown, f'{HEADS}{branch}', '--not', *self.list_copies(base))
        return read_commit_log(logged or '')


@dataclass(slots=True, kw_only=True, frozen=True)
class WorktreeBriefs:
    root: Path
    git: GitRunner
    codec: Codec
    events: Codec = field(default_factory=create_json_codec)

    def list_roots(self) -> tuple[Path, ...]:
        listed = (self.git.run_git('worktree', 'list', '--porcelain') or '').splitlines()
        named = (line.removeprefix(WORKTREE) for line in listed if line.startswith(WORKTREE))
        return tuple(dict.fromkeys(path.resolve() for path in (self.root, *map(Path, named))))

    def read_events(self, shelf: DirectoryBriefShelf) -> tuple[BriefEvent, ...]:
        log = shelf.directory.joinpath(EVENT_FILE)
        if not log.is_file():
            return ()

        with guard_access(log, 'read'):
            return read_events(self.events, log.read_text(encoding='utf-8', errors='replace'))

    def read_title(self, shelf: DirectoryBriefShelf, name: str) -> str:
        path = shelf.locate(name)
        with guard_access(path, 'read'):
            text = path.read_text(encoding='utf-8', errors='replace')
        brief = read_brief(self.codec, name, text)
        return brief.frontmatter.title if isinstance(brief, Brief) else ''

    def read_titles(self, shelf: DirectoryBriefShelf) -> dict[str, str]:
        return {
            name: self.read_title(shelf, name) for name in shelf.list_names() if count_task(name)
        }

    def read(self, plan_id: str) -> BriefRecord:
        states = (root.joinpath(STATE_DIRECTORY) for root in self.list_roots())
        shelves = tuple(DirectoryBriefShelf(state=state, plan_id=plan_id) for state in states)
        titles = chain.from_iterable(self.read_titles(shelf).items() for shelf in shelves)
        events = chain.from_iterable(map(self.read_events, shelves))
        return BriefRecord(titles=dict(titles), events=tuple(sorted(events, key=attrgetter('at'))))


@dataclass(slots=True, kw_only=True, frozen=True)
class FileSnapshotStore:
    directory: Path
    pages: PageStore
    codec: Codec = field(default_factory=create_json_codec)

    def read(self) -> Snapshot | None:
        path = self.directory.joinpath(SNAPSHOT_FILE)
        if not path.is_file():
            return None

        with guard_access(path, 'read'):
            snapshot = self.codec.decode(path.read_bytes(), Snapshot)
        return None if isinstance(snapshot, MalformedDocumentError) else snapshot

    def write(self, snapshot: Snapshot) -> None:
        self.pages.write(SNAPSHOT_FILE, f'{self.codec.encode_text(snapshot)}\n')
