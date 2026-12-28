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
    is_launched: bool = False
    has_failed: bool = False


class RunLog(DTO, frozen=True, kw_only=True, gc=False):
    runs: tuple[Run, ...] = ()

    @property
    def last(self) -> Run | None:
        return self.runs[-1] if self.runs else None

    @property
    def is_open(self) -> bool:
        return self.last is not None and self.last.ended_at is None

    def open(self, event: BriefEvent) -> RunLog:
        ended = (run for run in self.runs if run.ended_at is not None)
        is_launched = event.event != 'handed_out'
        run = Run(started_at=event.at, agent=event.agent, is_launched=is_launched)
        return RunLog(runs=(*ended, run))

    def replace_last(self, run: Run) -> RunLog:
        return RunLog(runs=(*self.runs[:-1], run))

    def carry_on(self, event: BriefEvent) -> RunLog:
        if self.last is None or not self.is_open:
            return self.open(event)
        return self.replace_last(self.last.replace_with(is_launched=True))

    def close(self, event: BriefEvent) -> RunLog:
        if self.last is None:
            return self
        has_failed = event.event == 'failed'
        return self.replace_last(self.last.replace_with(ended_at=event.at, has_failed=has_failed))

    def add(self, event: BriefEvent) -> RunLog:
        if event.event == 'handed_out':
            return self.open(event)
        return self.close(event) if event.event in ENDINGS else self.carry_on(event)

    def measure(self, now: datetime) -> timedelta | None:
        spans = [(run.ended_at or now) - run.started_at for run in self.runs]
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
        last = log.last
        if last is not None and last.ended_at is None:
            return 'running' if last.is_launched else 'handed_out'

        if name in self.committed:
            return 'committed'

        if last is None:
            return 'not_started'
        return 'failed' if last.has_failed else 'returned'

    def report(self, name: str) -> TaskProgress:
        log = self.trace(name)
        return TaskProgress(
            name=name,
            title=self.briefs.titles.get(name, ''),
            state=self.judge(name, log),
            agent='' if log.last is None else log.last.agent,
            spent=log.measure(self.now),
        )

    def report_all(self) -> tuple[TaskProgress, ...]:
        return tuple(map(self.report, sorted(self.briefs.names, key=count_task)))
