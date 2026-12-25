"""An epic in memory: its files, its cases and a GitHub that the printed commands change."""

from dataclasses import dataclass, field
from itertools import batched
from pathlib import Path
from typing import TYPE_CHECKING

from red_thread_casefile.domain import CaseLedger, CaseRecord
from red_thread_core.redaction import create_secret_patterns
from red_thread_plans.domain import PLAN_FILE
from red_thread_plans.epics.domain import EPIC_FILE
from red_thread_plans.epics.errors import EpicRejectedError
from red_thread_plans.epics.publishing import EpicPublisher
from red_thread_plans.epics.services import EpicPlanner
from red_thread_plans.errors import MissingPlanError, PlanExistsError
from red_thread_plans.issues.domain import IssueLink, IssueLinks
from red_thread_plans.issues.services import IssueDesk
from red_thread_plans.packaged import load_epic_outline, load_issue_wording, load_outline
from red_thread_plans.schemas import write_plan
from red_thread_plans.services import Planner

from tests.casefile.ledger.builders import (
    CASE_ID,
    QUEUE_LINES,
    QUEUE_PATH,
    create_case,
    create_finding,
)
from tests.casefile.ledger.memory import MemoryPageStore, MemorySourceTree
from tests.codec import YAML
from tests.core.timekeeping.clock import FixedClock
from tests.plans.document.builders import SOUND_SECTIONS, create_frontmatter, edit_plan, fill_plan
from tests.plans.epics.builders import (
    EPIC_ID,
    create_epic_frontmatter,
    create_fields,
    write_sound_epic,
)
from tests.plans.issues.builders import create_tracked
from tests.plans.issues.memory import MemoryIssueTracker

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from red_thread_plans.domain import Frontmatter, Status
    from red_thread_plans.epics.domain import TicketFields
    from red_thread_plans.issues.domain import Report, Step, TrackedIssue
    from red_thread_plans.policy import Problems

STATE = Path('.red-thread')
EPIC_PATH = STATE.joinpath('epics', EPIC_ID, EPIC_FILE)
DOCS = 'write-docs'
UNWRITTEN_ISSUE = 'issue: null'
FINISHED = ('status: accepted', 'status: done')
DECISION_TEXT = 'cap each job at five attempts'
KNOWN_TEXT = 'the sleep blocks the queue'

type Texts = dict[Path, str]


def create_ledger() -> CaseLedger:
    return CaseLedger(
        findings=(
            create_finding(finding_number=1, kind='known', text=KNOWN_TEXT),
            create_finding(finding_number=2, kind='decision', text=DECISION_TEXT, source='user'),
            create_finding(finding_number=3, kind='open'),
            create_finding(finding_number=4, kind='known'),
            create_finding(finding_number=5, kind='known', supersedes=('e4',)),
        )
    )


def start_records() -> dict[str, CaseRecord]:
    return {CASE_ID: CaseRecord(case=create_case(), ledger=create_ledger())}


def start_tree() -> MemorySourceTree:
    return MemorySourceTree(files={QUEUE_PATH: QUEUE_LINES})


def name_plan(slug: str) -> Path:
    return STATE.joinpath('tickets', slug, PLAN_FILE)


def create_ticket_plan(
    slug: str, *, status: Status = 'accepted', issue: str | None = None
) -> Frontmatter:
    return create_frontmatter(CASE_ID).replace_with(
        id=slug, title=f'Build {slug}', status=status, lights='on', epic=EPIC_ID, issue=issue
    )


def create_tickets(**changes: object) -> dict[str, TicketFields]:
    docs = create_fields(worktree='docs', owns=('docs/',))
    return {
        'count-attempts': create_fields(),
        'cap-attempts': create_fields(after=('count-attempts',)),
        DOCS: docs.replace_with(**changes),
    }


@dataclass(slots=True, kw_only=True, frozen=True)
class MemoryPlanRepository:
    path: Path
    texts: Texts = field(default_factory=dict)

    def exists(self) -> bool:
        return self.path in self.texts

    def read(self) -> str:
        if not self.exists():
            raise MissingPlanError(path=self.path)
        return self.texts[self.path]

    def create(self, text: str) -> Path:
        if self.exists():
            raise PlanExistsError(path=self.path)
        self.texts[self.path] = text
        return self.path


@dataclass(slots=True, kw_only=True, frozen=True)
class MemoryCaseShelf:
    records: dict[str, CaseRecord] = field(default_factory=start_records)

    def find(self, case_id: str) -> CaseRecord | None:
        return self.records.get(case_id)


@dataclass(slots=True, kw_only=True, frozen=True)
class MemoryTicketShelf:
    texts: Texts
    cases: MemoryCaseShelf
    tree: MemorySourceTree

    def find(self, plan_id: str) -> Planner | None:
        plan = MemoryPlanRepository(path=name_plan(plan_id), texts=self.texts)
        if not plan.exists():
            return None
        return Planner(
            shelf=self.cases,
            plan=plan,
            tree=self.tree,
            clock=FixedClock(),
            outline=load_outline(),
            codec=YAML,
        )

    def list_plan_ids(self) -> tuple[str, ...]:
        return tuple(path.parent.name for path in self.texts if path.name == PLAN_FILE)


def read_flags(arguments: Sequence[str]) -> dict[str, str]:
    return dict(batched(arguments, 2, strict=True))


def split_urls(flags: Mapping[str, str], name: str) -> tuple[str, ...]:
    return tuple(filter(None, flags.get(name, '').split(',')))


@dataclass(slots=True, kw_only=True, frozen=True)
class MemoryOwner:
    texts: Texts
    bodies: MemoryPageStore
    tracker: MemoryIssueTracker

    def read_body(self, path: str) -> str:
        return self.bodies.files[str(Path(path).relative_to(self.bodies.root))]

    def create(self, step: Step) -> None:
        flags = read_flags(step.command[3:])
        issue = create_tracked(
            number=len(self.tracker.issues) + 1,
            title=flags['--title'],
            body=self.read_body(flags['--body-file']),
            parent=flags.get('--parent'),
            blocked_by=split_urls(flags, '--blocked-by'),
        )
        self.tracker.issues[issue.url] = issue
        self.record(Path(step.purpose.rpartition(' in ')[2]), issue.url)

    def edit(self, step: Step) -> None:
        url = step.command[3]
        flags = read_flags(step.command[4:])
        issue = self.tracker.issues[url]
        parent = flags.get('--parent')
        removed = split_urls(flags, '--remove-blocked-by')
        kept = (link for link in issue.blocked_by.nodes if link.url not in removed)
        added = (IssueLink(url=link) for link in split_urls(flags, '--add-blocked-by'))
        self.tracker.issues[url] = issue.replace_with(
            title=flags.get('--title', issue.title),
            body=self.read_body(flags['--body-file']) if '--body-file' in flags else issue.body,
            parent=issue.parent if parent is None else IssueLink(url=parent),
            blocked_by=IssueLinks(nodes=(*kept, *added)),
        )

    def close(self, step: Step) -> None:
        url = step.command[3]
        self.tracker.issues[url] = self.tracker.issues[url].replace_with(state='CLOSED')

    def record(self, path: Path, url: str) -> None:
        self.texts[path] = edit_plan(self.texts[path], ((UNWRITTEN_ISSUE, f'issue: {url}'),))

    def run(self, report: Report) -> None:
        verbs = {'create': self.create, 'edit': self.edit, 'close': self.close}
        for step in report.steps:
            verbs[step.command[2]](step)


@dataclass(slots=True, kw_only=True, frozen=True)
class MemoryEpic:
    texts: Texts = field(default_factory=dict)
    cases: MemoryCaseShelf = field(default_factory=MemoryCaseShelf)
    tree: MemorySourceTree = field(default_factory=start_tree)
    tracker: MemoryIssueTracker = field(default_factory=MemoryIssueTracker)
    bodies: MemoryPageStore = field(default_factory=MemoryPageStore)

    @property
    def planner(self) -> EpicPlanner:
        return EpicPlanner(
            shelf=self.cases,
            tickets=MemoryTicketShelf(texts=self.texts, cases=self.cases, tree=self.tree),
            epic=MemoryPlanRepository(path=EPIC_PATH, texts=self.texts),
            tree=self.tree,
            clock=FixedClock(),
            outline=load_epic_outline(),
            codec=YAML,
        )

    @property
    def publisher(self) -> EpicPublisher:
        desk = IssueDesk(
            tracker=self.tracker,
            bodies=self.bodies,
            patterns=create_secret_patterns(),
            wording=load_issue_wording(),
            codec=YAML,
        )
        return EpicPublisher(planner=self.planner, desk=desk)

    @property
    def owner(self) -> MemoryOwner:
        return MemoryOwner(texts=self.texts, bodies=self.bodies, tracker=self.tracker)

    def write_plan(self, frontmatter: Frontmatter) -> None:
        text = write_plan(YAML, frontmatter, load_outline())
        self.texts[name_plan(frontmatter.id)] = fill_plan(text, SOUND_SECTIONS)

    def find_problems(self) -> Problems:
        try:
            self.planner.load()
        except EpicRejectedError as rejected:
            return rejected.problems
        return ()

    def edit(self, path: Path, *edits: tuple[str, str]) -> None:
        self.texts[path] = edit_plan(self.texts[path], edits)

    def drop(self, slug: str, reason: str) -> None:
        before, heading, after = self.texts[EPIC_PATH].partition(f'### {slug}\n')
        dropped = edit_plan(after, (('dropped: null', f'dropped: {reason}'),))
        self.texts[EPIC_PATH] = f'{before}{heading}{dropped}'

    def track(self, *issues: TrackedIssue) -> None:
        self.tracker.issues.update({issue.url: issue for issue in issues})

    def publish(self) -> Report:
        report = self.publisher.publish()
        self.owner.run(report)
        return report

    def close(self) -> Report:
        report = self.publisher.close()
        self.owner.run(report)
        return report


@dataclass(slots=True, kw_only=True, frozen=True)
class EpicState:
    tickets: Mapping[str, TicketFields]
    plans: tuple[Frontmatter, ...] = ()
    status: Status = 'accepted'
    issue: str | None = None
    edits: tuple[tuple[str, str], ...] = ()


def open_epic(state: EpicState) -> MemoryEpic:
    epic = MemoryEpic()
    frontmatter = create_epic_frontmatter(CASE_ID, status=state.status, issue=state.issue)
    epic.texts[EPIC_PATH] = write_sound_epic(frontmatter, state.tickets)
    epic.edit(EPIC_PATH, *state.edits)
    for plan in state.plans:
        epic.write_plan(plan)
    return epic
