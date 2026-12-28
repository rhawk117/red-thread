"""Where each brief stands and how long its agents ran, folded from the events of its log."""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import reduce
from typing import TYPE_CHECKING

from red_thread_core.dto import DTO

from red_thread_plans.briefs.domain import TASK_NAME, count_task
from red_thread_plans.progress.domain import TaskProgress

if TYPE_CHECKING:
    from collections.abc import Iterable

    from red_thread_plans.progress.domain import BriefEvent, BriefRecord, Commit, TaskState

NAMED_TASK = re.compile(rf'\b{TASK_NAME.pattern}\b')
ENDINGS = frozenset({'returned', 'failed'})


class Run(DTO, frozen=True, kw_only=True, gc=False):
    started_at: datetime
    ended_at: datetime | None = None
    agent: str = ''
    agent_id: str = ''
    is_launched: bool = False
    is_replaced: bool = False
    has_failed: bool = False

    @property
    def is_working(self) -> bool:
        return self.ended_at is None and self.is_launched and not self.is_replaced


class RunLog(DTO, frozen=True, kw_only=True, gc=False):
    runs: tuple[Run, ...] = ()

    @property
    def current(self) -> Run | None:
        working = tuple(run for run in self.runs if run.is_working)
        return next(reversed(working or self.runs), None)

    @property
    def counted(self) -> tuple[Run, ...]:
        return tuple(
            run
            for run in self.runs
            if run.ended_at is not None or run.is_working or run is self.current
        )

    def find_open(self, agent_id: str) -> Run | None:
        is_known = any(run.agent_id == agent_id for run in self.runs)
        wanted = agent_id if is_known else ''
        unfinished = (run for run in reversed(self.runs) if run.ended_at is None)
        return next((run for run in unfinished if run.agent_id == wanted), None)

    def put_last(self, run: Run, former: Run | None = None) -> RunLog:
        others = (other for other in self.runs if other is not former)
        return self.replace_with(runs=(*others, run))

    def hand_out(self, event: BriefEvent) -> RunLog:
        kept = (run for run in self.runs if run.ended_at is not None or run.agent_id)
        former = tuple(run.replace_with(is_replaced=True) for run in kept)
        run = Run(started_at=event.at, agent=event.agent)
        return self.replace_with(runs=(*former, run))

    def carry_on(self, event: BriefEvent) -> RunLog:
        former = self.find_open(event.agent_id)
        run = former or Run(started_at=event.at, agent=event.agent)
        known = run.replace_with(
            agent_id=event.agent_id or run.agent_id, is_launched=True, is_replaced=False
        )
        return self.put_last(known, former)

    def close(self, event: BriefEvent) -> RunLog:
        run = self.find_open(event.agent_id)
        if run is None:
            return self

        ended = run.replace_with(
            ended_at=event.at,
            agent_id=event.agent_id or run.agent_id,
            has_failed=event.event == 'failed',
        )
        return self.put_last(ended, run)

    def add(self, event: BriefEvent) -> RunLog:
        if event.event == 'handed_out':
            return self.hand_out(event)
        return self.close(event) if event.event in ENDINGS else self.carry_on(event)

    def measure(self, now: datetime) -> timedelta | None:
        spans = [(run.ended_at or now) - run.started_at for run in self.counted]
        return sum(spans, timedelta()) if spans else None


def name_committed_tasks(commits: Iterable[Commit]) -> frozenset[str]:
    messages = (NAMED_TASK.finditer(commit.message) for commit in commits)
    return frozenset(named.group() for found in messages for named in found)


@dataclass(slots=True, kw_only=True, frozen=True)
class TaskPolicy:
    briefs: BriefRecord
    committed: frozenset[str]
    now: datetime

    def trace(self, name: str) -> RunLog:
        events = (event for event in self.briefs.events if event.task == name)
        return reduce(RunLog.add, events, RunLog())

    def judge(self, name: str, log: RunLog) -> TaskState:
        current = log.current
        if current is not None and current.ended_at is None:
            return 'running' if current.is_launched else 'handed_out'

        if name in self.committed:
            return 'committed'

        if current is None:
            return 'not_started'
        return 'failed' if current.has_failed else 'returned'

    def report(self, name: str) -> TaskProgress:
        log = self.trace(name)
        return TaskProgress(
            name=name,
            title=self.briefs.titles.get(name, ''),
            state=self.judge(name, log),
            agent='' if log.current is None else log.current.agent,
            spent=log.measure(self.now),
        )

    def report_all(self) -> tuple[TaskProgress, ...]:
        return tuple(map(self.report, sorted(self.briefs.names, key=count_task)))
