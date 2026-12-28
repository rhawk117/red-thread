"""The words for a ticket's or a brief's status, for the time it took and for what changed."""

from collections import Counter
from typing import TYPE_CHECKING

from red_thread_core.documents import Link, Text
from red_thread_core.timekeeping import write_elapsed

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from datetime import timedelta

    from red_thread_core.documents import Line, Tone

    from red_thread_plans.progress.domain import (
        StatusUpdate,
        TaskProgress,
        TaskState,
        TicketProgress,
        TicketState,
    )

TICKET_STATES: Mapping[TicketState, str] = {
    'merged': 'merged',
    'stacked': 'merged into its stack',
    'in_review': 'in review',
    'building': 'building',
    'ready': 'ready to start',
    'waiting': 'waiting',
    'unpublished': 'not published yet',
    'planning': 'being planned',
    'closed': 'closed without merging',
}
TASK_STATES: Mapping[TaskState, str] = {
    'not_started': 'not started',
    'handed_out': 'handed out',
    'running': 'running',
    'returned': 'returned, not committed',
    'failed': 'failed',
    'committed': 'committed',
}
TONES: Mapping[TicketState | TaskState, Tone] = {
    'merged': 'good',
    'committed': 'good',
    'stacked': 'active',
    'in_review': 'active',
    'building': 'active',
    'handed_out': 'active',
    'running': 'active',
    'returned': 'open',
    'ready': 'open',
    'closed': 'flag',
    'failed': 'flag',
}
NAMED_STATES: tuple[TaskState, ...] = ('running', 'failed', 'returned')
NO_TICKETS = 'no tickets'
ALL_FINISHED = 'nothing is left to wait for'


def find_tone(state: TicketState | TaskState) -> Tone | None:
    return TONES.get(state)


def describe_task(state: TaskState) -> str:
    return TASK_STATES[state]


def write_span(span: timedelta | None) -> str:
    return '' if span is None else write_elapsed(span)


def name_pull(url: str) -> str:
    return f'#{url.rpartition("/")[2]}'


def describe_ticket(ticket: TicketProgress) -> Line:
    is_waiting = ticket.waits_for is not None
    state = f'waits for {ticket.waits_for}' if is_waiting else TICKET_STATES[ticket.state]
    if ticket.pull is None:
        return (Text(value=state),)
    return (Text(value=f'{state}, '), Link(url=ticket.pull, label=name_pull(ticket.pull)))


def tally_states(tickets: Sequence[TicketProgress]) -> str:
    counted = Counter(ticket.state for ticket in tickets)
    named = (
        f'{counted[state]} {words}' for state, words in TICKET_STATES.items() if counted[state]
    )
    return ', '.join(named) or NO_TICKETS


def name_tasks(tasks: Sequence[TaskProgress], state: TaskState) -> str:
    names = ' and '.join(task.name for task in tasks if task.state == state)
    return f'{names} {state}' if names else ''


def count_tasks(ticket: TicketProgress) -> str:
    tasks = ticket.tasks
    if not tasks:
        return ''

    committed = sum(task.state == 'committed' for task in tasks)
    counted = f'{committed} of {len(tasks)} committed'
    named = () if ticket.state == 'merged' else NAMED_STATES
    return ', '.join((counted, *filter(None, (name_tasks(tasks, state) for state in named))))


def write_change(slug: str, before: TicketState | None, after: TicketState) -> str:
    if before is None:
        return f'{slug}: new, {TICKET_STATES[after]}'
    return f'{slug}: {TICKET_STATES[after]}, was {TICKET_STATES[before]}'


def write_changes(update: StatusUpdate) -> str:
    before, after = update.before, update.progress.states
    changed = (
        write_change(slug, before.get(slug), state)
        for slug, state in after.items()
        if before.get(slug) != state
    )
    gone = (f'{slug}: no longer in the epic' for slug in before if slug not in after)
    finished = (ALL_FINISHED,) if update.progress.is_finished else ()
    return '\n'.join((*changed, *gone, *finished))
