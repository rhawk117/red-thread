"""TaskPolicy: what the events of a brief and the commits say about its state and its time."""

from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING, get_args

import pytest
from hypothesis import given
from hypothesis import strategies as st
from red_thread_plans.progress.domain import EventName
from red_thread_plans.progress.policy import TaskPolicy, name_committed_tasks

from tests.params import as_params
from tests.plans.progress.builders import (
    LATER,
    NOW,
    create_commit,
    create_event,
    create_record,
)

if TYPE_CHECKING:
    from red_thread_plans.progress.domain import BriefEvent, TaskProgress, TaskState

TASK = 'T1'
EVENT_NAMES: tuple[EventName, ...] = get_args(EventName.__value__)


@dataclass(slots=True, kw_only=True, frozen=True)
class Course:
    name: str
    events: tuple[tuple[EventName, int], ...]
    state: TaskState
    minutes: int | None
    is_committed: bool = False
    marks: tuple[pytest.MarkDecorator, ...] = ()

    def follow(self) -> TaskProgress:
        events = (create_event(event, minutes, task=TASK) for event, minutes in self.events)
        committed = frozenset({TASK}) if self.is_committed else frozenset()
        briefs = create_record(*events, T1='Count')
        return TaskPolicy(briefs=briefs, committed=committed, now=NOW).report(TASK)


def course_cases() -> pytest.MarkDecorator:
    handed_out: tuple[EventName, int] = ('handed_out', 0)
    launched: tuple[EventName, int] = ('launched', 1)
    returned: tuple[EventName, int] = ('returned', 30)
    courses = (
        Course(name='only-written', events=(), state='not_started', minutes=None),
        Course(name='handed-out', events=(handed_out,), state='handed_out', minutes=LATER),
        Course(name='running', events=(handed_out, launched), state='running', minutes=LATER),
        Course(
            name='start-seen-after-the-launch',
            events=(handed_out, launched, ('resumed', 2)),
            state='running',
            minutes=LATER,
        ),
        Course(name='returned', events=(handed_out, returned), state='returned', minutes=30),
        Course(
            name='returned-from-the-background',
            events=(handed_out, launched, returned),
            state='returned',
            minutes=30,
        ),
        Course(name='failed', events=(handed_out, ('failed', 2)), state='failed', minutes=2),
        Course(
            name='second-try',
            events=(handed_out, returned, ('resumed', 40)),
            state='running',
            minutes=50,
        ),
        Course(
            name='second-try-returned',
            events=(handed_out, returned, ('resumed', 40), ('returned', 45)),
            state='returned',
            minutes=35,
        ),
        Course(
            name='handed-out-again',
            events=(handed_out, returned, ('handed_out', 50)),
            state='handed_out',
            minutes=40,
        ),
        Course(
            name='first-one-lost',
            events=(handed_out, ('handed_out', 50)),
            state='handed_out',
            minutes=10,
        ),
        Course(
            name='return-without-a-start', events=(returned,), state='not_started', minutes=None
        ),
        Course(
            name='committed',
            events=(handed_out, returned),
            state='committed',
            minutes=30,
            is_committed=True,
        ),
        Course(
            name='committed-without-events',
            events=(),
            state='committed',
            minutes=None,
            is_committed=True,
        ),
        Course(
            name='at-work-after-its-commit',
            events=(handed_out, returned, ('resumed', 40)),
            state='running',
            minutes=50,
            is_committed=True,
        ),
    )
    return pytest.mark.parametrize('course', as_params(courses))


def create_events(steps: list[tuple[EventName, int]]) -> list[BriefEvent]:
    in_time = sorted(minutes for _, minutes in steps)
    names = (name for name, _ in steps)
    return [create_event(name, minutes) for name, minutes in zip(names, in_time, strict=True)]


class TestTaskPolicy:
    steps = st.lists(st.tuples(st.sampled_from(EVENT_NAMES), st.integers(0, LATER)), max_size=8)

    @course_cases()
    def test_the_events_of_a_brief_give_its_state_and_its_time(self, course: Course) -> None:
        task = course.follow()

        spent = None if course.minutes is None else timedelta(minutes=course.minutes)
        assert (task.state, task.spent) == (course.state, spent)
        assert (task.name, task.title) == (TASK, 'Count')

    def test_the_agent_named_is_the_one_that_was_given_the_brief_last(self) -> None:
        events = (
            create_event('handed_out', agent='first'),
            create_event('failed', 1, agent='first'),
            create_event('handed_out', 2, agent='second'),
        )

        policy = TaskPolicy(briefs=create_record(*events), committed=frozenset(), now=NOW)

        assert policy.report(TASK).agent == 'second'

    @given(steps=steps)
    def test_agents_never_work_longer_than_the_time_since_the_first_event(
        self, steps: list[tuple[EventName, int]]
    ) -> None:
        events = create_events(steps)
        policy = TaskPolicy(briefs=create_record(*events), committed=frozenset(), now=NOW)

        spent = policy.report(TASK).spent

        first = events[0].at if events else NOW
        assert spent is None or timedelta() <= spent <= NOW - first

    def test_briefs_are_listed_by_number_with_those_only_the_log_knows(self) -> None:
        record = create_record(create_event('handed_out', task='T2'), T10='Last', T1='First')
        policy = TaskPolicy(briefs=record, committed=frozenset(), now=NOW)

        assert [task.name for task in policy.report_all()] == ['T1', 'T2', 'T10']


class TestSecondAgent:
    earlier = (
        create_event('handed_out', agent='first'),
        create_event('launched', 1, agent='first', agent_id='a1'),
    )
    later = (
        create_event('handed_out', 21, agent='second'),
        create_event('launched', 22, agent='second', agent_id='b2'),
    )

    def report(self, *events: BriefEvent) -> TaskProgress:
        briefs = create_record(*events)
        return TaskPolicy(briefs=briefs, committed=frozenset(), now=NOW).report(TASK)

    def test_another_turn_of_the_first_agent_leaves_the_second_at_work(self) -> None:
        returned = create_event('returned', 20, agent='first', agent_id='a1')
        turn = (
            create_event('resumed', 25, agent='first', agent_id='a1'),
            create_event('returned', 26, agent='first', agent_id='a1'),
        )

        task = self.report(*self.earlier, returned, *self.later, *turn)

        assert (task.state, task.agent) == ('running', 'second')
        assert task.spent == timedelta(minutes=20 + LATER - 21)

    def test_the_first_agent_stopping_late_does_not_end_the_second(self) -> None:
        late = create_event('returned', 30, agent='first', agent_id='a1')

        task = self.report(*self.earlier, *self.later, late)

        assert (task.state, task.agent) == ('running', 'second')

    def test_the_second_agent_stopping_ends_its_own_run(self) -> None:
        stopped = create_event('returned', 40, agent='second', agent_id='b2')

        assert self.report(*self.earlier, *self.later, stopped).state == 'returned'


class TestCommittedTasks:
    numbers = st.integers(min_value=1, max_value=99)

    @given(number=numbers)
    def test_a_commit_that_names_a_task_commits_that_one_alone(self, number: int) -> None:
        commit = create_commit(f'feat(queue): count each attempt (T{number})')

        assert name_committed_tasks((commit,)) == {f'T{number}'}

    def test_the_body_of_a_commit_counts_and_a_longer_word_does_not(self) -> None:
        commits = (
            create_commit('feat: count\n\nT1 and T2.'),
            create_commit('fix: read T0 and PT3'),
        )

        assert name_committed_tasks(commits) == {'T1', 'T2'}
