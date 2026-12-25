"""Publishing one plan: its issue's body on disk, the gh commands left to run, and its close."""

from dataclasses import dataclass
from itertools import chain
from pathlib import Path
from typing import TYPE_CHECKING

from red_thread_casefile.views import Annotator
from red_thread_core.dto import DTO
from red_thread_core.writers.escapes import unescape

from red_thread_plans.issues.commands import write_creation, write_drop
from red_thread_plans.issues.domain import IssueDraft, Report, TicketPlace
from red_thread_plans.issues.errors import UnpublishedError
from red_thread_plans.issues.landing import ClosePolicy, LandingPolicy, sort_merged
from red_thread_plans.issues.markup import MarkupPolicy
from red_thread_plans.issues.policy import BodyPolicy, SyncPolicy, get_standing_problem
from red_thread_plans.issues.redaction import SecretPolicy
from red_thread_plans.issues.schemas import FindingScribe, TicketWriter
from red_thread_plans.issues.signature import sign_body
from red_thread_plans.policy import create_grounds
from red_thread_plans.services import SoundPlan, count_grounds, get_ledgers

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from datetime import date

    from red_thread_casefile.domain import CaseRecord
    from red_thread_core.codec import Codec
    from red_thread_core.redaction import SecretPatterns
    from red_thread_core.store import PageStore

    from red_thread_plans.errors import PlanError
    from red_thread_plans.issues.domain import IssueWording, Step, TrackedIssue
    from red_thread_plans.issues.errors import SecretInIssueError
    from red_thread_plans.issues.landing import Pulls
    from red_thread_plans.issues.store import IssueTracker
    from red_thread_plans.services import Checked, Planner

PLAN_BODY = 'issue.md'
CARRIER_DEPTH = 10


class IssuePage(DTO, frozen=True, kw_only=True, gc=False):
    label: str
    file_name: str
    title: str
    text: str
    record: Path
    url: str | None = None
    fold: str = ''

    @property
    def prose(self) -> str:
        return self.text.removesuffix(f'{self.fold}\n')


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


def name_plan_work(plan: SoundPlan) -> TicketWork:
    label = f'plan {plan.document.frontmatter.id}'
    return TicketWork(label=label, file_name=PLAN_BODY, plan=plan)


def gather_pulls(tracker: IssueTracker, branches: Iterable[str], target: str) -> dict[str, Pulls]:
    pulls: dict[str, Pulls] = {}
    unread = frozenset(branches)
    for _ in range(CARRIER_DEPTH):
        pulls.update((branch, tracker.list_pulls(branch)) for branch in sorted(unread))
        merged = sort_merged(chain.from_iterable(pulls.values()))
        unread = frozenset(pull.base_ref_name for pull in merged) - pulls.keys() - {target}
    return pulls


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

    def get_page_problem(self, page: IssuePage) -> PlanError | None:
        body = BodyPolicy(label=page.label, body=page.text, budget=self.wording.budget)
        return (
            self.get_secret_problem(f'the title of {page.label}', page.title)
            or self.get_secret_problem(f'the body of {page.label}', page.text)
            or self.get_secret_problem(f'the body of {page.label}', unescape(page.text))
            or body.get_budget_problem()
            or body.get_length_problem()
            or MarkupPolicy(label=page.label, prose=page.prose).get_tag_problem()
        )

    def get_drop_problem(self, label: str, reason: str) -> SecretInIssueError | None:
        return self.get_secret_problem(f'the reason {label} was dropped', reason)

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

    def compose_ticket(self, work: TicketWork) -> IssuePage:
        frontmatter = work.plan.document.frontmatter
        writer = TicketWriter(
            document=work.plan.document,
            scribe=self.create_scribe(work.plan.records, frontmatter.head),
            wording=self.wording,
            codec=self.codec,
            place=work.place,
        )
        return IssuePage(
            label=work.label,
            file_name=work.file_name,
            title=frontmatter.title,
            text=writer.render(),
            record=work.plan.path,
            url=frontmatter.issue,
            fold=writer.write_stamp(),
        )

    def draft_ticket(self, work: TicketWork) -> IssueDraft:
        draft = self.draft(self.compose_ticket(work))
        return draft.replace_with(parent=work.parent, blocked_by=work.blocked_by)

    def compare(self, draft: IssueDraft, siblings: frozenset[str] = frozenset()) -> Report:
        if draft.url is None:
            return Report(steps=(write_creation(draft),))

        tracked = self.tracker.find_issue(draft.url)
        return SyncPolicy(draft=draft, tracked=tracked, siblings=siblings).report

    def drop(self, label: str, tracked: TrackedIssue, reason: str) -> Step:
        if problem := self.get_drop_problem(label, reason):
            raise problem

        return write_drop(label, tracked.url, reason)

    def read_landing(self, created: Mapping[str, date], target: str) -> LandingPolicy:
        pulls = gather_pulls(self.tracker, created, target)
        return LandingPolicy(target=target, pulls=pulls, created=created)


@dataclass(slots=True, kw_only=True, frozen=True)
class PlanPublisher:
    planner: Planner
    desk: IssueDesk

    def check(self) -> Checked:
        plan = self.planner.load()
        page = self.desk.compose_ticket(name_plan_work(plan))
        is_done = plan.document.frontmatter.status == 'done'
        problem = None if is_done else self.desk.get_page_problem(page)
        if problem is not None:
            raise problem

        return count_grounds(plan.document)

    def load(self, *, allows_retired: bool = False) -> SoundPlan:
        plan = self.planner.load(allows_retired=allows_retired)
        if problem := get_standing_problem(plan.document.frontmatter):
            raise problem

        return plan

    def publish(self) -> Report:
        plan = self.load()
        work = name_plan_work(plan)
        if plan.document.frontmatter.status == 'done':
            return Report(notes=(f'{work.label} is done: there is nothing to publish',))

        return self.desk.compare(self.desk.draft_ticket(work))

    def close(self) -> Report:
        plan = self.load(allows_retired=True)
        frontmatter, label = plan.document.frontmatter, name_plan_work(plan).label
        is_done = frontmatter.status == 'done'
        if frontmatter.issue is None and is_done:
            return Report(notes=(f'{label} is done and has no issue: there is nothing to close',))

        if frontmatter.issue is None:
            raise UnpublishedError(label=label)

        branch, tracker = frontmatter.work_branch, self.desk.tracker
        created = {branch: frontmatter.created}
        return ClosePolicy(
            label=label,
            record=str(plan.path),
            branch=branch,
            tracked=tracker.find_issue(frontmatter.issue),
            landing=self.desk.read_landing(created, tracker.get_default_branch()),
            is_done=is_done,
        ).report
