"""A ticket's plan: the frontmatter the scripts read and write, and the parts of its body."""

import re
from datetime import date
from itertools import chain, pairwise
from typing import TYPE_CHECKING, Literal

import msgspec
from red_thread_casefile.domain import Filled
from red_thread_core.dto import DTO
from red_thread_core.lines import Line, cut_at, find_enclosed, find_fenced

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    from red_thread_casefile.domain import FindingKind
    from red_thread_core.lines import Cut

type Status = Literal['draft', 'accepted', 'done']
type Lights = Literal['on', 'off']
type RiskPart = Literal['signal', 'tasks', 'handling']

TICKET_HOME = 'tickets'
EPIC_HOME = 'epics'
BRIEF_HOME = 'briefs'
STATE_DEPTH = 2
PLAN_FILE = 'plan.md'
HEADING = '## '
ITEM = '- '
RESTING_KINDS: tuple[FindingKind, ...] = ('decision', 'known')
SETTLED: tuple[Status, ...] = ('accepted', 'done')
ALIAS = re.compile(r'C[1-9]\d*')
WHOLE_ID = r'C[1-9]\d*\.(?:T[1-9]\d*\.)?e[1-9]\d*'
FINDING_ID = re.compile(rf'\b{WHOLE_ID}\b')
ACCEPTANCE = 'Acceptance'
TASKS = 'Tasks'
RISKS = 'Risks'
CHANGES = 'Changes'
TASK = re.compile(r'(?P<number>[1-9]\d*)\.\s+\S.*')
TASK_NUMBER = re.compile(r'[1-9]\d*')
TASK_LIST = re.compile(r'(?:all|[1-9]\d*(?:(?:, ?| and |, and )[1-9]\d*)*)\.?', re.IGNORECASE)
LISTED = re.compile(r'\s*(?:[-*+]|\d+[.)])\s.*')
SUBHEADING = re.compile(r'#{1,6}\s.*')
RISK_PARTS: tuple[RiskPart, ...] = ('signal', 'tasks', 'handling')
INTERVENTION = re.compile(r'you intervene\b.*', re.IGNORECASE)
HANDLING = re.compile(r'(?:accept|mitigate|you intervene)\b.*', re.IGNORECASE)


class Outline(DTO, frozen=True, kw_only=True, forbid_unknown_fields=True, gc=False):
    sections: tuple[str, ...]
    required: tuple[str, ...]


class Frontmatter(DTO, frozen=True, kw_only=True, forbid_unknown_fields=True, gc=False):
    id: str
    title: str
    status: Status = 'draft'
    revision: int = 1
    created: date
    head: str | None = None
    cases: dict[str, str] = msgspec.field(default_factory=dict)
    lights: Lights | None = None
    branch: Filled | None = None
    epic: str | None = None
    issue: str | None = None

    @property
    def work_branch(self) -> str:
        return self.branch or self.id

    @property
    def is_done(self) -> bool:
        return self.status == 'done'


def find_cited_finding_ids(line: Line) -> tuple[str, ...]:
    return tuple(match.group() for match in FINDING_ID.finditer(line.text))


class Section(DTO, frozen=True, kw_only=True, gc=False):
    title: str
    number: int
    lines: tuple[Line, ...] = ()

    @property
    def is_empty(self) -> bool:
        return not any(line.text.strip() for line in self.lines)


class Criterion(DTO, frozen=True, kw_only=True, gc=False):
    number: int
    lines: tuple[Line, ...]

    @property
    def finding_ids(self) -> tuple[str, ...]:
        return tuple(chain.from_iterable(map(find_cited_finding_ids, self.lines)))


def list_open_pairs(
    lines: tuple[Line, ...], fenced: frozenset[int]
) -> tuple[tuple[Line, Line], ...]:
    return tuple(
        (before, after)
        for before, after in pairwise(lines)
        if not fenced.issuperset((before.number, after.number))
    )


def ends_item(before: Line, after: Line) -> bool:
    is_nested = not after.text[:1].strip()
    return not is_nested and (before.is_blank or SUBHEADING.fullmatch(after.text) is not None)


def list_item_lines(cut: Cut, fenced: frozenset[int]) -> tuple[Line, ...]:
    lines = (cut.head, *cut.body)
    pairs = list_open_pairs(lines, fenced)
    end = next((after.number for before, after in pairs if ends_item(before, after)), None)
    return lines if end is None else tuple(line for line in lines if line.number < end)


def read_criteria(lines: tuple[Line, ...]) -> tuple[Criterion, ...]:
    fenced = find_fenced(lines)
    items = (
        list_item_lines(cut, fenced) for cut in cut_at(lines, ITEM, find_enclosed(lines)).parts
    )
    return tuple(
        Criterion(
            number=item[0].number,
            lines=tuple(line for line in item if line.number not in fenced),
        )
        for item in items
    )


class Risk(DTO, frozen=True, kw_only=True, gc=False):
    name: str
    line: int
    subject: str
    parts: dict[str, str] = msgspec.field(default_factory=dict)

    @property
    def missing(self) -> tuple[RiskPart, ...]:
        return tuple(part for part in RISK_PARTS if part not in self.parts)

    @property
    def signal(self) -> str:
        return self.parts.get('signal', '')

    @property
    def handling(self) -> str:
        return self.parts.get('handling', '')

    @property
    def tasks(self) -> tuple[int, ...]:
        return tuple(map(int, TASK_NUMBER.findall(self.parts.get('tasks', ''))))

    @property
    def has_task_list(self) -> bool:
        return TASK_LIST.fullmatch(self.parts.get('tasks', '')) is not None

    @property
    def has_known_handling(self) -> bool:
        return HANDLING.fullmatch(self.handling) is not None

    @property
    def stops_work(self) -> bool:
        return INTERVENTION.fullmatch(self.handling) is not None


def find_section(sections: Iterable[Section], title: str) -> Section | None:
    return next((section for section in sections if section.title == title), None)


class PlanDocument(DTO, frozen=True, kw_only=True, gc=False):
    frontmatter: Frontmatter
    sections: tuple[Section, ...] = ()
    risks: tuple[Risk, ...] = ()
    stray_risk_lines: tuple[Line, ...] = ()
    stray: Line | None = None

    def find_section(self, title: str) -> Section | None:
        return find_section(self.sections, title)

    @property
    def lines(self) -> tuple[Line, ...]:
        return tuple(chain.from_iterable(section.lines for section in self.sections))

    @property
    def criteria(self) -> tuple[Criterion, ...]:
        acceptance = self.find_section(ACCEPTANCE)
        return () if acceptance is None else read_criteria(acceptance.lines)

    @property
    def task_numbers(self) -> frozenset[int]:
        tasks = self.find_section(TASKS)
        lines = () if tasks is None else tasks.lines
        fenced = find_fenced(lines)
        written = (line.text for line in lines if line.number not in fenced)
        found = filter(None, map(TASK.fullmatch, written))
        return frozenset(int(match['number']) for match in found)


def find_state(path: Path) -> Path:
    return path.parents[STATE_DEPTH]


class Opening(DTO, frozen=True, kw_only=True, gc=False):
    id: str
    title: str
    case_ids: tuple[str, ...]


class MissingCase(DTO, frozen=True, kw_only=True, gc=False):
    case_id: str
    alias: str | None = None
    found: str | None = None

    @property
    def is_path(self) -> bool:
        return '/' in self.case_id
