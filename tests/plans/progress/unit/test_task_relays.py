"""TaskPolicy for a brief that a second agent was given: whose run each event starts and ends."""

from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.progress.policy import TaskPolicy

from tests.params import as_params
from tests.plans.progress.builders import LATER, NOW, create_event, create_record

if TYPE_CHECKING:
    from red_thread_plans.progress.domain import BriefEvent, TaskProgress, TaskState

TASK = 'T1'
FIRST: tuple[BriefEvent, ...] = (
    create_event('handed_out', agent='first'),
    create_event('launched', 1, agent='first', agent_id='a1'),
)
FIRST_RETURNED = create_event('returned', 20, agent='first', agent_id='a1')
SECOND_HANDED_OUT = create_event('handed_out', 21, agent='second')
SECOND_LAUNCHED = create_event('launched', 22, agent='second', agent_id='b2')
SECOND_RETURNED = create_event('returned', 40, agent='second', agent_id='b2')
FIRST_RESUMED = create_event('resumed', 45, agent='first', agent_id='a1')
FIRST_RETURNED_LATE = create_event('returned', 50, agent='first', agent_id='a1')


@dataclass(slots=True, kw_only=True, frozen=True)
class Relay:
    name: str
    events: tuple[BriefEvent, ...]
    state: TaskState
    agent: str
    minutes: int
    is_committed: bool = False
    marks: tuple[pytest.MarkDecorator, ...] = ()

    def follow(self) -> TaskProgress:
        committed = frozenset({TASK}) if self.is_committed else frozenset()
        briefs = create_record(*FIRST, *self.events)
        return TaskPolicy(briefs=briefs, committed=committed, now=NOW).report(TASK)


def relay_cases() -> pytest.MarkDecorator:
    second = (SECOND_HANDED_OUT, SECOND_LAUNCHED)
    another_turn = (FIRST_RESUMED, FIRST_RETURNED_LATE)
    refused = create_event('failed', 23, agent='second')
    relays = (
        Relay(
            name='another-turn-of-the-first-leaves-the-second-at-work',
            events=(FIRST_RETURNED, *second, *another_turn),
            state='running',
            agent='second',
            minutes=20 + (LATER - 21) + 5,
        ),
        Relay(
            name='the-first-stops-late-while-the-second-works',
            events=(*second, FIRST_RETURNED_LATE),
            state='running',
            agent='second',
            minutes=50 + (LATER - 21),
        ),
        Relay(
            name='the-second-stops-and-the-first-was-killed',
            events=(*second, SECOND_RETURNED),
            state='returned',
            agent='second',
            minutes=19,
        ),
        Relay(
            name='both-ran-at-the-same-time',
            events=(*second, SECOND_RETURNED, FIRST_RETURNED_LATE),
            state='returned',
            agent='first',
            minutes=50 + 19,
        ),
        Relay(
            name='the-second-was-refused-and-the-first-goes-on',
            events=(FIRST_RETURNED, SECOND_HANDED_OUT, FIRST_RESUMED),
            state='running',
            agent='first',
            minutes=20 + (LATER - 45),
        ),
        Relay(
            name='the-second-was-refused-and-the-first-commits',
            events=(FIRST_RETURNED, SECOND_HANDED_OUT, *another_turn),
            state='committed',
            agent='first',
            minutes=20 + 5,
            is_committed=True,
        ),
        Relay(
            name='the-second-was-refused-while-the-first-worked',
            events=(SECOND_HANDED_OUT, FIRST_RETURNED_LATE),
            state='returned',
            agent='first',
            minutes=50,
        ),
        Relay(
            name='the-second-could-not-start-and-the-first-goes-on',
            events=(FIRST_RETURNED, SECOND_HANDED_OUT, refused, FIRST_RESUMED),
            state='running',
            agent='first',
            minutes=20 + 2 + (LATER - 45),
        ),
        Relay(
            name='the-second-returned-and-the-first-is-sent-on',
            events=(FIRST_RETURNED, *second, SECOND_RETURNED, FIRST_RESUMED),
            state='running',
            agent='first',
            minutes=20 + 19 + (LATER - 45),
        ),
        Relay(
            name='the-first-takes-a-turn-before-the-second-is-let-in',
            events=(FIRST_RETURNED, SECOND_HANDED_OUT, *another_turn, SECOND_LAUNCHED),
            state='running',
            agent='second',
            minutes=20 + 5 + (LATER - 21),
        ),
        Relay(
            name='a-second-end-of-the-same-run',
            events=(FIRST_RETURNED, FIRST_RETURNED_LATE),
            state='returned',
            agent='first',
            minutes=20,
        ),
    )
    return pytest.mark.parametrize('relay', as_params(relays))


class TestSecondAgent:
    @relay_cases()
    def test_each_agent_starts_and_ends_only_its_own_runs(self, relay: Relay) -> None:
        task = relay.follow()

        assert (task.state, task.agent) == (relay.state, relay.agent)
        assert task.spent == timedelta(minutes=relay.minutes)
