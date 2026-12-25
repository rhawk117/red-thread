"""Publishing one plan: its issue's body on disk, the gh commands left to run, and its close."""

from dataclasses import dataclass
from itertools import chain
from pathlib import Path
from typing import TYPE_CHECKING

from red_thread_casefile.views import Annotator
from red_thread_core.dto import DTO

from red_thread_plans.issues.commands import write_creation, write_drop
from red_thread_plans.issues.domain import IssueDraft, Report, TicketPlace
from red_thread_plans.issues.errors import UnpublishedError
from red_thread_plans.issues.policy import (
    BodyPolicy,
    ClosePolicy,
    LandingPolicy,
    SyncPolicy,
    get_standing_problem,
)
from red_thread_plans.issues.redaction import SecretPolicy
from red_thread_plans.issues.schemas import FindingScribe, TicketWriter
from red_thread_plans.issues.signature import sign_body
from red_thread_plans.policy import create_grounds
from red_thread_plans.services import SoundPlan, get_ledgers

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from red_thread_casefile.domain import CaseRecord
    from red_thread_core.codec import Codec
    from red_thread_core.redaction import SecretPatterns
    from red_thread_core.store import PageStore

    from red_thread_plans.issues.domain import IssueWording, Step, TrackedIssue
    from red_thread_plans.issues.errors import IssueOverBudgetError, SecretInIssueError
    from red_thread_plans.issues.store import IssueTracker
    from red_thread_plans.services import Planner

PLAN_BODY = 'issue.md'


class IssuePage(DTO, frozen=True, kw_only=True, gc=False):
    label: str
    file_name: str
    title: str
    text: str
    record: Path
    url: str | None = None


class TicketWork(DTO, frozen=True, kw_only=True, gc=False):
    label: str
    file_name: str
    plan: SoundPlan
    place: TicketPlace | None = None
    parent: str | None = None
    blocked_by: tuple[str, ...] = ()


def merge_reports(reports: Iterable[Report]) -> Report:
    gathered = tuple(reports)
    return Report(
        steps=tuple(chain.from_iterable(report.steps for report in gathered)),
        waiting=tuple(chain.from_iterable(report.waiting for report in gathered)),
        notes=tuple(chain.from_iterable(report.notes for report in gathered)),
    )


@dataclass(slots=True, kw_only=True, frozen=True)
class IssueDesk:
    tracker: IssueTracker
    bodies: PageStore
    patterns: SecretPatterns
    wording: IssueWording
    codec: Codec

    def create_scribe(self, records: Mapping[str, CaseRecord], head: str | None) -> FindingScribe:
        return FindingScribe(
            findings=create_grounds(get_ledgers(records)).live,
            annotator=Annotator(head=head),
            wording=self.wording,
        )

    def get_secret_problem(self, label: str, text: str) -> SecretInIssueError | None:
        return SecretPolicy(label=label, text=text, patterns=self.patterns).get_secret_problem()

    def get_page_problem(self, page: IssuePage) -> SecretInIssueError | IssueOverBudgetError | None:
        body = BodyPolicy(label=page.label, body=page.text, budget=self.wording.budget)
        return (
            self.get_secret_problem(f'the title of {page.label}', page.title)
            or self.get_secret_problem(f'the body of {page.label}', page.text)
            or body.get_budget_problem()
        )

    def draft(self, page: IssuePage) -> IssueDraft:
        if problem := self.get_page_problem(page):
            raise problem

        body = sign_body(page.text)
        return IssueDraft(
            label=page.label,
            title=page.title,
            body=body,
            body_file=self.bodies.write(page.file_name, body),
            record=page.record,
            url=page.url,
        )

    def draft_ticket(self, work: TicketWork) -> IssueDraft:
        frontmatter = work.plan.document.frontmatter
        text = TicketWriter(
            document=work.plan.document,
            scribe=self.create_scribe(work.plan.records, frontmatter.head),
            wording=self.wording,
            codec=self.codec,
            place=work.place,
        ).render()
        page = IssuePage(
            label=work.label,
            file_name=work.file_name,
            title=frontmatter.title,
            text=text,
            record=work.plan.path,
            url=frontmatter.issue,
        )
        return self.draft(page).replace_with(parent=work.parent, blocked_by=work.blocked_by)

    def compare(self, draft: IssueDraft, siblings: frozenset[str] = frozenset()) -> Report:
        if draft.url is None:
            return Report(steps=(write_creation(draft),))

        tracked = self.tracker.find_issue(draft.url)
        return SyncPolicy(draft=draft, tracked=tracked, siblings=siblings).report

    def drop(self, label: str, tracked: TrackedIssue, reason: str) -> Step:
        if problem := self.get_secret_problem(f'the reason {label} was dropped', reason):
            raise problem

        return write_drop(label, tracked.url, reason)


@dataclass(slots=True, kw_only=True, frozen=True)
class PlanPublisher:
    planner: Planner
    desk: IssueDesk

    def load(self) -> SoundPlan:
        plan = self.planner.load()
        if problem := get_standing_problem(plan.document.frontmatter):
            raise problem

        return plan

    def publish(self) -> Report:
        plan = self.load()
        frontmatter = plan.document.frontmatter
        label = f'plan {frontmatter.id}'
        if frontmatter.status == 'done':
            return Report(notes=(f'{label} is done: there is nothing to publish',))

        work = TicketWork(label=label, file_name=PLAN_BODY, plan=plan)
        return self.desk.compare(self.desk.draft_ticket(work))

    def close(self) -> Report:
        frontmatter = self.load().document.frontmatter
        label = f'plan {frontmatter.id}'
        is_done = frontmatter.status == 'done'
        if frontmatter.issue is None and is_done:
            return Report(notes=(f'{label} is done and has no issue: there is nothing to close',))

        if frontmatter.issue is None:
            raise UnpublishedError(label=label)

        branch = frontmatter.work_branch
        pulls = {branch: self.desk.tracker.list_pulls(branch)}
        return ClosePolicy(
            label=label,
            record=str(self.planner.plan.path),
            branch=branch,
            tracked=self.desk.tracker.find_issue(frontmatter.issue),
            landing=LandingPolicy(pulls=pulls),
            is_done=is_done,
        ).report
