"""Reads how far an epic is, writes its status page, and watches until a ticket moves on."""

from dataclasses import dataclass
from itertools import chain
from typing import TYPE_CHECKING

from red_thread_core.dto import DTO
from red_thread_core.errors import RedThreadError

from red_thread_plans.issues.policy import LandingPolicy
from red_thread_plans.issues.services import gather_pulls
from red_thread_plans.progress.domain import (
    STATUS_PAGE,
    BriefRecord,
    EpicProgress,
    Snapshot,
    StatusUpdate,
    TicketEvidence,
)
from red_thread_plans.progress.pages import render_status_page
from red_thread_plans.progress.policy import (
    CommitPolicy,
    TicketPolicy,
    WorkFinder,
    list_current_pulls,
)
from red_thread_plans.progress.schemas import create_pulled_commit

if TYPE_CHECKING:
    from collections.abc import Mapping

    from red_thread_core.redaction import SecretPatterns
    from red_thread_core.store import Notices, PageStore
    from red_thread_core.timekeeping import Clock, Pause

    from red_thread_plans.domain import Frontmatter
    from red_thread_plans.epics.domain import EpicTicket
    from red_thread_plans.epics.policy import WorktreeStack
    from red_thread_plans.epics.services import EpicPlanner, SoundEpic
    from red_thread_plans.issues.domain import PullRequest
    from red_thread_plans.progress.domain import Commit, TicketState
    from red_thread_plans.progress.store import (
        BriefRecords,
        CommitLog,
        SnapshotStore,
        WorkTracker,
    )

type Pulls = tuple[PullRequest, ...]
type Commits = dict[str, tuple[Commit, ...]]

MISSED_READS = 3


def list_planned(epic: SoundEpic) -> tuple[tuple[WorktreeStack, EpicTicket], ...]:
    return tuple((stack, ticket) for stack, ticket in epic.placed if ticket.slug in epic.plans)


@dataclass(slots=True, kw_only=True, frozen=True)
class ProgressReader:
    planner: EpicPlanner
    tracker: WorkTracker
    commits: CommitLog
    briefs: BriefRecords
    patterns: SecretPatterns
    clock: Clock

    def list_known_commits(self, base: str, plan: Frontmatter, pulls: Pulls) -> tuple[Commit, ...]:
        pulled = chain.from_iterable(pull.commits for pull in pulls)
        local = self.commits.list_commits(base, plan.work_branch)
        return (*map(create_pulled_commit, pulled), *local)

    def add_remote_commits(
        self, epic: SoundEpic, landing: LandingPolicy, known: Commits
    ) -> Commits:
        unseen = {
            ticket.slug: epic.plans[ticket.slug].work_branch
            for stack, ticket in list_planned(epic)
            if not epic.plans[ticket.slug].is_done
            and not CommitPolicy(stack=stack, landing=landing, commits=known).list_own(ticket)
        }
        pushed = self.tracker.list_branches() if unseen else frozenset()
        base = epic.document.frontmatter.base
        found = {
            slug: self.tracker.list_commits(base, branch)
            for slug, branch in unseen.items()
            if branch in pushed
        }
        return {**known, **found}

    def list_commits(self, epic: SoundEpic, landing: LandingPolicy) -> Commits:
        base = epic.document.frontmatter.base
        plans = {ticket.slug: epic.plans[ticket.slug] for _, ticket in list_planned(epic)}
        known = {
            slug: self.list_known_commits(base, plan, landing.list_own(plan.work_branch))
            for slug, plan in plans.items()
        }
        return self.add_remote_commits(epic, landing, known)

    def read_briefs(self, ticket: EpicTicket) -> BriefRecord:
        if ticket.plan is None:
            return BriefRecord()

        record = self.briefs.read(ticket.plan)
        scrub = self.patterns.scrub_text
        return record.replace_with(
            titles={name: scrub(title) for name, title in record.titles.items()}
        )

    def is_issue_closed(self, plan: Frontmatter, landing: LandingPolicy) -> bool:
        if plan.issue is None or plan.is_done or list_current_pulls(landing, plan):
            return False
        return self.tracker.find_issue(plan.issue).is_closed

    def gather(self, epic: SoundEpic, landing: LandingPolicy) -> dict[str, TicketEvidence]:
        commits = self.list_commits(epic, landing)
        return {
            ticket.slug: TicketEvidence(
                briefs=self.read_briefs(ticket),
                commits=CommitPolicy(stack=stack, landing=landing, commits=commits).list_own(
                    ticket
                ),
                is_issue_closed=self.is_issue_closed(epic.plans[ticket.slug], landing),
            )
            for stack, ticket in list_planned(epic)
        }

    def read(self) -> EpicProgress:
        epic = self.planner.load(allows_retired=True)
        frontmatter = epic.document.frontmatter
        pulls = gather_pulls(self.tracker, epic.branches, frontmatter.base)
        landing = LandingPolicy(target=frontmatter.base, pulls=pulls, created=epic.branches)
        evidence = self.gather(epic, landing)
        now = self.clock.now()
        works = (
            WorkFinder(stack=stack, landing=landing).find(
                ticket, evidence.get(ticket.slug, TicketEvidence())
            )
            for stack, ticket in epic.placed
        )
        return EpicProgress(
            id=frontmatter.id,
            title=self.patterns.scrub_text(frontmatter.title),
            base=frontmatter.base,
            issue=frontmatter.issue,
            read_at=now,
            tickets=tuple(TicketPolicy(work=work, now=now).report() for work in works),
        )


class Watch(DTO, frozen=True, kw_only=True, gc=False):
    update: StatusUpdate
    missed: int = 0

    @property
    def is_quiet(self) -> bool:
        progress = self.update.progress
        return progress.states == self.update.before and not progress.is_finished


@dataclass(slots=True, kw_only=True, frozen=True)
class EpicMonitor:
    reader: ProgressReader
    pages: PageStore
    snapshots: SnapshotStore
    pause: Pause
    notices: Notices

    def refresh(self, before: Mapping[str, TicketState] | None = None) -> StatusUpdate:
        progress = self.reader.read()
        page = self.pages.write(STATUS_PAGE, render_status_page(progress))
        self.snapshots.write(Snapshot(read_at=progress.read_at, states=progress.states))
        states = progress.states if before is None else before
        return StatusUpdate(progress=progress, page=page, before=dict(states))

    def try_refresh(self, before: Mapping[str, TicketState]) -> StatusUpdate | RedThreadError:
        try:
            return self.refresh(before)
        except RedThreadError as error:
            return error

    def miss(self, watch: Watch, error: RedThreadError) -> Watch:
        missed = watch.missed + 1
        if missed == MISSED_READS:
            raise error

        self.notices.warn(f'{error}. The page still shows the last read; the watch goes on.')
        return watch.replace_with(missed=missed)

    def look_again(self, watch: Watch, seconds: float) -> Watch:
        self.pause.wait(seconds)
        update = self.try_refresh(watch.update.before)
        if isinstance(update, RedThreadError):
            return self.miss(watch, update)
        return Watch(update=update)

    def watch(self, seconds: float) -> StatusUpdate:
        last = self.snapshots.read()
        watch = Watch(update=self.refresh(None if last is None else last.states))
        while watch.is_quiet:
            watch = self.look_again(watch, seconds)
        return watch.update
