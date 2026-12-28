"""The words of a status: a ticket's line, the tallies and what changed since the last read."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, get_args

import pytest
from red_thread_core.writers.markdown import write_markdown_line
from red_thread_plans.progress.domain import StatusUpdate, TaskProgress, TaskState, TicketState
from red_thread_plans.progress.views import (
    ALL_FINISHED,
    NO_TICKETS,
    TASK_STATES,
    TICKET_STATES,
    count_tasks,
    describe_ticket,
    tally_states,
    write_changes,
)

from tests.core.writers.reading import read_markdown
from tests.params import as_params
from tests.plans.issues.builders import name_pull
from tests.plans.progress.builders import create_progress, create_ticket_progress

if TYPE_CHECKING:
    from collections.abc import Mapping

    from red_thread_plans.progress.domain import TicketProgress

CAP = 'cap-attempts'
COUNT = 'count-attempts'


@dataclass(slots=True, kw_only=True, frozen=True)
class Description:
    name: str
    ticket: TicketProgress
    words: str
    marks: tuple[pytest.MarkDecorator, ...] = ()


@dataclass(slots=True, kw_only=True, frozen=True)
class Change:
    name: str
    after: Mapping[str, TicketState]
    lines: tuple[str, ...]
    before: Mapping[str, TicketState] = field(default_factory=dict)
    marks: tuple[pytest.MarkDecorator, ...] = ()


def description_cases() -> pytest.MarkDecorator:
    descriptions = (
        Description(name='ready', ticket=create_ticket_progress(), words='ready to start'),
        Description(
            name='waiting',
            ticket=create_ticket_progress(state='waiting', waits_for=COUNT),
            words=f'waits for {COUNT}',
        ),
        Description(
            name='in-review',
            ticket=create_ticket_progress(state='in_review', pull=name_pull(12)),
            words=f'in review, [#12]({name_pull(12)})',
        ),
    )
    return pytest.mark.parametrize('description', as_params(descriptions))


def change_cases() -> pytest.MarkDecorator:
    changes = (
        Change(name='none', before={CAP: 'ready'}, after={CAP: 'ready'}, lines=('',)),
        Change(
            name='moved',
            before={CAP: 'in_review', COUNT: 'ready'},
            after={CAP: 'merged', COUNT: 'ready'},
            lines=(f'{CAP}: merged, was in review',),
        ),
        Change(name='added', after={CAP: 'waiting'}, lines=(f'{CAP}: new, waiting',)),
        Change(
            name='dropped',
            before={CAP: 'ready', COUNT: 'ready'},
            after={CAP: 'ready'},
            lines=(f'{COUNT}: no longer in the epic',),
        ),
        Change(
            name='finished',
            before={CAP: 'in_review'},
            after={CAP: 'merged'},
            lines=(f'{CAP}: merged, was in review', ALL_FINISHED),
        ),
    )
    return pytest.mark.parametrize('change', as_params(changes))


def create_task(state: TaskState, name: str = 'T1') -> TaskProgress:
    return TaskProgress(name=name, title='Count', state=state)


class TestTicketWords:
    @description_cases()
    def test_a_ticket_is_described_with_what_it_waits_for_or_its_pull_request(
        self, description: Description
    ) -> None:
        written = write_markdown_line(describe_ticket(description.ticket))

        assert read_markdown(written) == description.words

    def test_every_state_has_words(self) -> None:
        assert set(TICKET_STATES) == set(get_args(TicketState.__value__))
        assert set(TASK_STATES) == set(get_args(TaskState.__value__))


class TestTallies:
    def test_the_states_are_counted_from_the_furthest_on(self) -> None:
        tickets = (
            create_ticket_progress(state='ready'),
            create_ticket_progress(state='merged'),
            create_ticket_progress(state='ready'),
        )

        assert tally_states(tickets) == '1 merged, 2 ready to start'

    def test_an_epic_without_tickets_says_so(self) -> None:
        assert tally_states(()) == NO_TICKETS

    def test_briefs_are_counted_and_those_not_committed_yet_are_named(self) -> None:
        tasks = (
            create_task('committed'),
            create_task('running', 'T2'),
            create_task('running', 'T3'),
            create_task('failed', 'T4'),
            create_task('returned', 'T5'),
            create_task('not_started', 'T6'),
        )
        ticket = create_ticket_progress(state='in_review', tasks=tasks)

        counted = '1 of 6 committed'
        assert count_tasks(ticket) == f'{counted}, T2 and T3 running, T4 failed, T5 returned'
        assert count_tasks(ticket.replace_with(state='merged')) == counted

    def test_a_ticket_without_briefs_counts_none(self) -> None:
        assert not count_tasks(create_ticket_progress())


class TestChanges:
    @change_cases()
    def test_each_ticket_that_moved_is_named_with_both_states(self, change: Change) -> None:
        tickets = (
            create_ticket_progress(slug, state=state) for slug, state in change.after.items()
        )
        progress = create_progress(*tickets)
        update = StatusUpdate(
            progress=progress, page=Path('status.html'), before=dict(change.before)
        )

        assert write_changes(update) == '\n'.join(change.lines)
