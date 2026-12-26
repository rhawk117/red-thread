"""A plan's publisher over a plan, a case, a source tree and a tracker held in memory."""

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from red_thread_casefile.domain import CaseLedger, CaseRecord
from red_thread_core.redaction import create_secret_patterns
from red_thread_plans.issues.services import PLAN_BODY, IssueDesk, PlanPublisher
from red_thread_plans.packaged import load_issue_wording, load_outline
from red_thread_plans.services import Planner

from tests.casefile.ledger.builders import QUEUE_LINES, QUEUE_PATH, create_case, create_finding
from tests.casefile.ledger.memory import MemoryPageStore, MemorySourceTree
from tests.codec import YAML
from tests.core.timekeeping.clock import FixedClock
from tests.plans.document.builders import TITLE, edit_plan, write_sound_plan
from tests.plans.document.memory import MemoryCaseShelf, MemoryPlanRepository
from tests.plans.issues.builders import create_tracked, name_issue
from tests.plans.issues.memory import MemoryIssueTracker

if TYPE_CHECKING:
    from red_thread_plans.issues.domain import PullRequest, TrackedIssue

type Edit = tuple[str, str]

CASE_ID = '20261121-retry-queue-slowdown'
PLAN_PATH = Path('.red-thread/tickets/20261126-cap-retries/plan.md')
ISSUE = name_issue(1)
ACCEPTED: tuple[Edit, ...] = (
    ('status: draft', 'status: accepted'),
    ('lights: null', "lights: 'on'"),
)
DONE: Edit = ('status: accepted', 'status: done')
PUBLISHED: Edit = ('issue: null', f'issue: {ISSUE}')
QUOTED_LINE = 3


@dataclass(slots=True, kw_only=True, frozen=True)
class PublisherHarness:
    plan: MemoryPlanRepository
    shelf: MemoryCaseShelf
    tree: MemorySourceTree
    tracker: MemoryIssueTracker
    bodies: MemoryPageStore
    publisher: PlanPublisher

    @property
    def body(self) -> str:
        return self.bodies.files[PLAN_BODY]

    def edit(self, *edits: Edit) -> None:
        self.plan.texts[PLAN_PATH] = edit_plan(self.plan.read(), edits)

    def replace_first_finding(self) -> None:
        record = self.shelf.records[CASE_ID]
        later = create_finding(finding_number=3, kind='known', supersedes=('e1',))
        ledger = record.ledger.replace_with(findings=(*record.ledger.findings, later))
        self.shelf.records[CASE_ID] = record.replace_with(ledger=ledger)

    def replace_ground_of_first_finding(self) -> None:
        record = self.shelf.records[CASE_ID]
        first, *rest = record.ledger.findings
        lost = create_finding(finding_number=3, kind='open')
        later = create_finding(finding_number=4, kind='known', supersedes=('e3',))
        resting = first.replace_with(rests_on='the log of one run (e3)')
        ledger = record.ledger.replace_with(findings=(resting, *rest, lost, later))
        self.shelf.records[CASE_ID] = record.replace_with(ledger=ledger)

    def reword_first_finding(self, text: str) -> None:
        record = self.shelf.records[CASE_ID]
        first, *rest = record.ledger.findings
        ledger = record.ledger.replace_with(findings=(first.replace_with(text=text), *rest))
        self.shelf.records[CASE_ID] = record.replace_with(ledger=ledger)

    def track(self, issue: TrackedIssue) -> None:
        self.tracker.issues[issue.url] = issue

    def offer(self, branch: str, *pulls: PullRequest) -> None:
        self.tracker.pulls[branch] = pulls

    def publish_first_issue(self) -> None:
        self.publisher.publish()
        self.track(create_tracked(title=TITLE, body=self.body.replace('\n', '\r\n')))
        self.edit(PUBLISHED)


def create_ledger() -> CaseLedger:
    return CaseLedger(
        findings=(
            create_finding(
                finding_number=1,
                kind='known',
                text='the queue keeps the attempts',
                citation=f'{QUEUE_PATH}:{QUOTED_LINE}',
                quote=QUEUE_LINES[QUOTED_LINE - 1].strip(),
            ),
            create_finding(
                finding_number=2, kind='decision', text='the cap is five', source='user'
            ),
        )
    )


def create_publisher_harness(*edits: Edit) -> PublisherHarness:
    text = edit_plan(write_sound_plan(CASE_ID), edits)
    plan = MemoryPlanRepository(path=PLAN_PATH, texts={PLAN_PATH: text})
    tree = MemorySourceTree(files={QUEUE_PATH: QUEUE_LINES})
    tracker = MemoryIssueTracker()
    bodies = MemoryPageStore()
    record = CaseRecord(case=create_case(), ledger=create_ledger())
    shelf = MemoryCaseShelf(records={CASE_ID: record})
    planner = Planner(
        shelf=shelf,
        plan=plan,
        tree=tree,
        clock=FixedClock(),
        outline=load_outline(),
        codec=YAML,
    )
    desk = IssueDesk(
        tracker=tracker,
        bodies=bodies,
        patterns=create_secret_patterns(),
        wording=load_issue_wording(),
        codec=YAML,
    )
    return PublisherHarness(
        plan=plan,
        shelf=shelf,
        tree=tree,
        tracker=tracker,
        bodies=bodies,
        publisher=PlanPublisher(planner=planner, desk=desk),
    )
