"""Epic text and tickets the epic tests share: the skeleton init writes, filled in."""

from datetime import date
from typing import TYPE_CHECKING

from red_thread_core.lines import Line
from red_thread_plans.epics.domain import (
    EpicDocument,
    EpicFrontmatter,
    EpicTicket,
    TicketFields,
)
from red_thread_plans.epics.schemas import read_epic, write_epic
from red_thread_plans.packaged import load_epic_outline

from tests.codec import YAML
from tests.plans.document.builders import fill_plan

if TYPE_CHECKING:
    from collections.abc import Mapping

    from red_thread_plans.domain import Status

EPIC_ID = '20261126-stop-endless-retries'
TITLE = 'Stop endless retries'
CREATED = date(2026, 11, 26)
BASE = 'main'
INTENT = 'No job may block the queue without end (C1.e1).'
WHY = 'The owner set the cap at five. (C1.e2)'
STACK_ORDER = ('count-attempts', 'cap-attempts', 'log-attempts', 'write-docs')
STACK_BASES = (BASE, 'count-attempts', 'cap-attempts', BASE)


def create_epic_frontmatter(
    *case_ids: str, status: Status = 'draft', issue: str | None = None
) -> EpicFrontmatter:
    return EpicFrontmatter(
        id=EPIC_ID,
        title=TITLE,
        status=status,
        created=CREATED,
        base=BASE,
        cases={f'C{number}': case_id for number, case_id in enumerate(case_ids, 1)},
        issue=issue,
    )


def create_fields(
    *,
    delivers: str = 'A capped job is not run again.',
    why: str = WHY,
    worktree: str = 'queue',
    owns: tuple[str, ...] = ('src/queue.py',),
    after: tuple[str, ...] = (),
    plan: str | None = None,
    dropped: str | None = None,
) -> TicketFields:
    return TicketFields(
        delivers=delivers,
        why=why,
        worktree=worktree,
        owns=owns,
        after=after,
        plan=plan,
        dropped=dropped,
    )


def place_ticket(slug: str, fields: TicketFields, line: int = 1) -> EpicTicket:
    return EpicTicket(
        slug=slug,
        line=line,
        delivers=Line(number=line, text=fields.delivers),
        why=Line(number=line, text=fields.why),
        worktree=fields.worktree,
        owns=fields.owns,
        after=fields.after,
        plan=fields.plan,
        dropped=fields.dropped,
    )


def write_ticket(slug: str, fields: TicketFields) -> str:
    return f'### {slug}\n\n```yaml\n{YAML.encode_text(fields)}```\n'


def write_tickets(tickets: Mapping[str, TicketFields]) -> str:
    return '\n'.join(write_ticket(slug, fields) for slug, fields in tickets.items())


def fill_epic(text: str, tickets: Mapping[str, TicketFields]) -> str:
    return fill_plan(text, {'Intent': INTENT, 'Tickets': write_tickets(tickets)})


def write_sound_epic(frontmatter: EpicFrontmatter, tickets: Mapping[str, TicketFields]) -> str:
    return fill_epic(write_epic(YAML, frontmatter, load_epic_outline()), tickets)


def read_document(text: str) -> EpicDocument:
    document = read_epic(YAML, text)
    assert isinstance(document, EpicDocument), document
    return document
