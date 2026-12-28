"""Where one ticket stands and how long it took, judged from its plan and its work."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from red_thread_plans.progress.domain import TicketProgress
from red_thread_plans.progress.policy.tasks import TaskPolicy, name_committed_tasks

if TYPE_CHECKING:
    from datetime import datetime, timedelta

    from red_thread_plans.domain import Frontmatter
    from red_thread_plans.issues.domain import PullRequest
    from red_thread_plans.progress.domain import TaskProgress, TicketState
    from red_thread_plans.progress.policy.work import TicketWork


def measure(start: datetime | None, end: datetime | None) -> timedelta | None:
    if start is None or end is None:
        return None
    return max(end, start) - start


@dataclass(slots=True, kw_only=True, frozen=True)
class TicketPolicy:
    work: TicketWork
    now: datetime

    def judge_pull(self, pull: PullRequest) -> TicketState:
        if pull.state == 'OPEN':
            return 'building' if pull.is_draft else 'in_review'

        if pull.merged_at is None:
            return 'closed'
        return 'merged' if self.work.has_landed else 'stacked'

    def judge_unstarted(self, plan: Frontmatter) -> TicketState:
        if plan.status == 'draft':
            return 'planning'

        if plan.issue is None:
            return 'unpublished'
        return 'ready' if self.work.waits_for is None else 'waiting'

    @property
    def state(self) -> TicketState:
        plan, pull = self.work.plan, self.work.pull
        if plan is None:
            return 'planning'

        if plan.is_done:
            return 'merged'

        if pull is not None:
            return self.judge_pull(pull)

        if self.work.evidence.is_issue_closed:
            return 'closed'
        return self.judge_unstarted(plan) if self.work.started_at is None else 'building'

    def measure_building(self) -> timedelta | None:
        pull = self.work.pull
        opened_at = None if pull is None else pull.created_at
        ended_at = self.now if self.state == 'building' else opened_at
        return measure(self.work.started_at, ended_at)

    def measure_review(self) -> timedelta | None:
        pull = self.work.pull
        if pull is None or pull.is_open_draft:
            return None

        ended_at = self.now if pull.state == 'OPEN' else pull.merged_at
        return measure(pull.created_at, ended_at)

    def list_tasks(self) -> tuple[TaskProgress, ...]:
        evidence = self.work.evidence
        committed = name_committed_tasks(evidence.commits)
        return TaskPolicy(briefs=evidence.briefs, committed=committed, now=self.now).report_all()

    def report(self) -> TicketProgress:
        work, state = self.work, self.state
        return TicketProgress(
            slug=work.ticket.slug,
            worktree=work.ticket.worktree,
            state=state,
            waits_for=work.waits_for if state == 'waiting' else None,
            issue=None if work.plan is None else work.plan.issue,
            pull=None if work.pull is None else work.pull.url,
            building=self.measure_building(),
            review=self.measure_review(),
            tasks=self.list_tasks(),
        )
