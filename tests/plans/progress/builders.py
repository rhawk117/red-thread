"""Events, commits and one ticket's work, each at a minute of the same working day."""

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from red_thread_plans.issues.domain import PullCommit
from red_thread_plans.progress.domain import (
    BriefEvent,
    BriefRecord,
    Commit,
    EpicProgress,
    TicketProgress,
)

from tests.plans.epics.builders import BASE, EPIC_ID, TITLE, create_fields, place_ticket
from tests.plans.issues.builders import create_pull

if TYPE_CHECKING:
    from red_thread_plans.epics.domain import EpicTicket
    from red_thread_plans.issues.domain import PullRequest
    from red_thread_plans.progress.domain import EventName

START = datetime(2026, 12, 1, 9, tzinfo=UTC)
LATER = 60
CODER = 'python-agent-tools:pip-squeak'


def tell_time(minutes: int) -> datetime:
    return START + timedelta(minutes=minutes)


NOW = tell_time(LATER)


def create_event(
    event: EventName,
    minutes: int = 0,
    *,
    task: str = 'T1',
    agent: str = CODER,
    agent_id: str = '',
) -> BriefEvent:
    return BriefEvent(at=tell_time(minutes), event=event, task=task, agent=agent, agent_id=agent_id)


def create_record(*events: BriefEvent, **titles: str) -> BriefRecord:
    return BriefRecord(titles=titles, events=events)


def create_commit(message: str = 'feat: count', minutes: int = 0, *, sha: str = 'a1') -> Commit:
    return Commit(sha=sha, message=message, authored_at=tell_time(minutes))


def create_pull_commit(headline: str, minutes: int = 0, *, sha: str = 'a1') -> PullCommit:
    return PullCommit(oid=sha, message_headline=headline, authored_date=tell_time(minutes))


def create_open_pull(
    base: str = BASE,
    *,
    number: int = 10,
    minutes: int = 0,
    is_draft: bool = False,
    commits: tuple[PullCommit, ...] = (),
) -> PullRequest:
    return create_pull(
        base,
        number=number,
        state='OPEN',
        merged_at=None,
        created_at=tell_time(minutes),
        is_draft=is_draft,
        commits=commits,
    )


def create_ticket(slug: str) -> EpicTicket:
    return place_ticket(slug, create_fields(plan=slug))


def create_progress(*tickets: TicketProgress) -> EpicProgress:
    return EpicProgress(id=EPIC_ID, title=TITLE, base=BASE, read_at=NOW, tickets=tickets)


def create_ticket_progress(slug: str = 'cap-attempts', **changes: object) -> TicketProgress:
    return TicketProgress(slug=slug, worktree='queue', state='ready').replace_with(**changes)
