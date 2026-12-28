"""An issue as it should be and as GitHub holds it, and the steps that bring the two in step."""

from datetime import datetime
from pathlib import Path
from typing import Literal, Protocol, runtime_checkable

from red_thread_casefile.domain import FindingKind, shorten_head
from red_thread_core.dto import DTO

from red_thread_plans.domain import Lights

type IssueState = Literal['OPEN', 'CLOSED']
type PullState = Literal['OPEN', 'CLOSED', 'MERGED']


@runtime_checkable
class Stamped(Protocol):
    @property
    def id(self) -> str: ...

    @property
    def revision(self) -> int: ...

    @property
    def head(self) -> str | None: ...


class IssuePart(DTO, frozen=True, kw_only=True, forbid_unknown_fields=True, gc=False):
    title: str
    section: str


class IssueWording(DTO, frozen=True, kw_only=True, forbid_unknown_fields=True, gc=False):
    budget: int
    provenance: str
    parts: tuple[IssuePart, ...]
    place: str
    stops: str
    grounds: str
    non_goals: str
    tickets: str
    lights: dict[Lights, str]
    kinds: dict[FindingKind, str]
    recorded: str
    rests_on_retired: str
    retired: str
    summary: str

    def fill_provenance(self, stamped: Stamped) -> str:
        head = shorten_head(stamped.head)
        return self.provenance.format(id=stamped.id, revision=stamped.revision, head=head)


class TicketPlace(DTO, frozen=True, kw_only=True, gc=False):
    epic: str
    slug: str
    worktree: str
    position: int
    size: int
    base: str
    below: str | None = None
    owns: tuple[str, ...] = ()


class IssueLink(DTO, frozen=True, kw_only=True, gc=False):
    url: str


class IssueLinks(DTO, frozen=True, kw_only=True, gc=False):
    nodes: tuple[IssueLink, ...] = ()

    @property
    def urls(self) -> frozenset[str]:
        return frozenset(link.url for link in self.nodes)


class TrackedIssue(DTO, frozen=True, kw_only=True, gc=False, rename='camel'):
    url: str
    title: str
    body: str
    state: IssueState
    parent: IssueLink | None = None
    blocked_by: IssueLinks = IssueLinks()

    @property
    def is_closed(self) -> bool:
        return self.state == 'CLOSED'


class PullCommit(DTO, frozen=True, kw_only=True, gc=False, rename='camel'):
    oid: str
    message_headline: str
    message_body: str = ''
    authored_date: datetime

    @property
    def message(self) -> str:
        return f'{self.message_headline}\n{self.message_body}'


class MergeCommit(DTO, frozen=True, kw_only=True, gc=False):
    oid: str


class PullRequest(DTO, frozen=True, kw_only=True, gc=False, rename='camel'):
    url: str
    state: PullState
    base_ref_name: str
    created_at: datetime | None = None
    closed_at: datetime | None = None
    merged_at: datetime | None = None
    merge_commit: MergeCommit | None = None
    is_draft: bool = False
    is_cross_repository: bool = False
    commits: tuple[PullCommit, ...] = ()

    @property
    def is_open_draft(self) -> bool:
        return self.is_draft and self.state == 'OPEN'


class GitBranch(DTO, frozen=True, kw_only=True, gc=False):
    name: str


class Repository(DTO, frozen=True, kw_only=True, gc=False, rename='camel'):
    default_branch_ref: GitBranch


class IssueDraft(DTO, frozen=True, kw_only=True, gc=False):
    label: str
    title: str
    body: str
    body_file: Path
    record: Path
    url: str | None = None
    parent: str | None = None
    blocked_by: tuple[str, ...] = ()


class Step(DTO, frozen=True, kw_only=True, gc=False):
    purpose: str
    command: tuple[str, ...]


class Report(DTO, frozen=True, kw_only=True, gc=False):
    steps: tuple[Step, ...] = ()
    waiting: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
