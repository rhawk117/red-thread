"""How far an epic is: the events of its briefs, and where each ticket and task stands."""

from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

import msgspec
from red_thread_core.dto import DTO

type EventName = Literal['handed_out', 'launched', 'resumed', 'returned', 'failed']
type TaskState = Literal['not_started', 'handed_out', 'running', 'returned', 'failed', 'committed']
type TicketState = Literal[
    'planning',
    'unpublished',
    'waiting',
    'ready',
    'building',
    'in_review',
    'closed',
    'stacked',
    'merged',
]
type Moment = Annotated[datetime, msgspec.Meta(tz=True)]

EVENT_FILE = 'events.jsonl'
STATUS_PAGE = 'status.html'
SNAPSHOT_FILE = 'status.json'
FINISHED: frozenset[TicketState] = frozenset({'merged', 'closed'})


class BriefEvent(DTO, frozen=True, kw_only=True, gc=False):
    at: Moment
    event: EventName
    task: str
    agent: str = ''
    agent_id: str = ''


class BriefRecord(DTO, frozen=True, kw_only=True, gc=False):
    titles: dict[str, str] = msgspec.field(default_factory=dict)
    events: tuple[BriefEvent, ...] = ()

    @property
    def names(self) -> frozenset[str]:
        return frozenset((*self.titles, *(event.task for event in self.events)))


class Commit(DTO, frozen=True, kw_only=True, gc=False):
    sha: str
    message: str
    authored_at: datetime


class TicketEvidence(DTO, frozen=True, kw_only=True, gc=False):
    briefs: BriefRecord = BriefRecord()
    commits: tuple[Commit, ...] = ()
    is_issue_closed: bool = False


class TaskProgress(DTO, frozen=True, kw_only=True, gc=False):
    name: str
    title: str
    state: TaskState
    agent: str = ''
    spent: timedelta | None = None


class TicketProgress(DTO, frozen=True, kw_only=True, gc=False):
    slug: str
    worktree: str
    state: TicketState
    waits_for: str | None = None
    issue: str | None = None
    pull: str | None = None
    building: timedelta | None = None
    review: timedelta | None = None
    tasks: tuple[TaskProgress, ...] = ()


class Snapshot(DTO, frozen=True, kw_only=True, gc=False):
    read_at: Moment
    states: dict[str, TicketState]


class EpicProgress(DTO, frozen=True, kw_only=True, gc=False):
    id: str
    title: str
    base: str
    issue: str | None = None
    read_at: datetime
    tickets: tuple[TicketProgress, ...] = ()

    @property
    def states(self) -> dict[str, TicketState]:
        return {ticket.slug: ticket.state for ticket in self.tickets}

    @property
    def is_finished(self) -> bool:
        return FINISHED.issuperset(self.states.values())


class StatusUpdate(DTO, frozen=True, kw_only=True, gc=False):
    progress: EpicProgress
    page: Path
    before: dict[str, TicketState] = msgspec.field(default_factory=dict)
