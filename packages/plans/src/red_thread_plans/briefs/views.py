"""What pull read and what check found, as text for the session that cuts the ticket."""

from typing import TYPE_CHECKING

from red_thread_casefile.domain import shorten_head

from red_thread_plans.graphs import list_waves
from red_thread_plans.issues.schemas import DEFAULT_BRANCH, write_code

if TYPE_CHECKING:
    from red_thread_plans.briefs.domain import Brief, BriefSet, Pulled, Ticket
    from red_thread_plans.issues.schemas import TicketStamp

NO_AGENT = 'no agent yet'
ORDER = 'Work down this list. The briefs on one line can run at the same time:'
EDITED = (
    'the text of the issue is not as publish wrote it: somebody edited it, so ask the owner which'
    ' text holds'
)


def join_codes(texts: tuple[str, ...]) -> str:
    return ', '.join(map(write_code, texts))


def describe_worktree(stamp: TicketStamp) -> str | None:
    if stamp.epic is None or stamp.worktree is None:
        return None
    return f'epic: {stamp.epic}, worktree {stamp.worktree}'


def list_place(ticket: Ticket) -> tuple[str, ...]:
    stamp = ticket.stamp
    base = DEFAULT_BRANCH if stamp.base is None else write_code(stamp.base)
    head = shorten_head(stamp.head)
    placed = (
        f'plan: {stamp.plan}, revision {stamp.revision}, planned at commit {head}',
        f'branch: {write_code(stamp.branch)}, cut from {base}',
        describe_worktree(stamp),
        f'owns: {join_codes(stamp.owns)}' if stamp.owns else 'owns: any path',
        f'lights: {stamp.lights or "not set, so treat them as on"}',
    )
    return tuple(line for line in placed if line is not None)


def describe_change(pulled: Pulled) -> str | None:
    ticket, before = pulled.ticket, pulled.before
    if before is None:
        return None

    was, now = before.stamp.revision, ticket.stamp.revision
    if was != now:
        return f'the ticket went from revision {was} to {now} since the last pull'

    if (before.title, before.body) != (ticket.title, ticket.body):
        return f'the ticket changed since the last pull, and its revision is still {now}'

    return 'the ticket is as the last pull read it'


def list_notes(pulled: Pulled) -> tuple[str, ...]:
    waits = ', '.join(pulled.waits_for)
    briefs = ', '.join(pulled.names)
    notes = (
        describe_change(pulled),
        None if pulled.is_as_written else EDITED,
        f'GitHub says it waits for {waits}' if waits else None,
        f'it has briefs already: {briefs}' if briefs else None,
    )
    return tuple(f'- {note}' for note in notes if note is not None)


def write_pulled(pulled: Pulled) -> str:
    ticket = pulled.ticket
    criteria = (f'{number}. {text}' for number, text in enumerate(ticket.criteria, 1))
    return '\n'.join((
        f'read issue {ticket.number}, "{ticket.title}", into {pulled.path}',
        *list_place(ticket),
        'criteria:',
        *criteria,
        *list_notes(pulled),
    ))


def write_brief_line(brief: Brief) -> str:
    fields = brief.frontmatter
    changes = '' if fields.owns else ', changes no file'
    return f'{brief.name} ({fields.agent or NO_AGENT}{changes})'


def write_cut(cut: BriefSet) -> str:
    briefs = cut.by_name
    waves = (
        f'{number}. {", ".join(write_brief_line(briefs[name]) for name in wave)}'
        for number, wave in enumerate(list_waves(cut.graph), 1)
    )
    met = len(cut.ticket.criteria)
    counts = f'briefs: {len(cut.briefs)}, criteria met: {met} of {met}'
    return '\n'.join((counts, ORDER, *waves))
