"""A ticket's plan: the frontmatter the scripts read and write, and the parts of its body."""

import re
from datetime import date
from itertools import chain
from typing import TYPE_CHECKING, Literal

import msgspec
from red_thread_casefile.domain import Filled
from red_thread_core.dto import DTO
from red_thread_core.lines import Line

if TYPE_CHECKING:
    from collections.abc import Iterable

    from red_thread_casefile.domain import FindingKind

type Status = Literal['draft', 'accepted', 'done']
type Lights = Literal['on', 'off']
type RiskPart = Literal['signal', 'tasks', 'handling']

TICKET_HOME = 'tickets'
EPIC_HOME = 'epics'
PLAN_FILE = 'plan.md'
HEADING = '## '
ITEM = '- '
RESTING_KINDS: tuple[FindingKind, ...] = ('decision', 'known')
SETTLED: tuple[Status, ...] = ('accepted', 'done')
FINDING_ID = re.compile(r'\bC[1-9]\d*\.(?:T[1-9]\d*\.)?e[1-9]\d*\b')
ACCEPTANCE = 'Acceptance'
TASKS = 'Tasks'
RISKS = 'Risks'
TASK = re.compile(r'(?P<number>[1-9]\d*)\.\s+\S.*')
TASK_NUMBER = re.compile(r'[1-9]\d*')
TASK_LIST = re.compile(r'(?:all|[1-9]\d*(?:(?:, ?| and |, and )[1-9]\d*)*)\.?', re.IGNORECASE)
LISTED = re.compile(r'\s*(?:[-*+]|\d+[.)])\s.*')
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


def is_item(line: Line) -> bool:
    return line.text.startswith(ITEM)


def find_cited_finding_ids(line: Line) -> tuple[str, ...]:
    return tuple(match.group() for match in FINDING_ID.finditer(line.text))


class Section(DTO, frozen=True, kw_only=True, gc=False):
    title: str
    number: int
    lines: tuple[Line, ...] = ()

    @property
    def is_empty(self) -> bool:
        return not any(line.text.strip() for line in self.lines)

    @property
    def items(self) -> tuple[Line, ...]:
        return tuple(line for line in self.lines if is_item(line))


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

    def find_section(self, title: str) -> Section | None:
        return find_section(self.sections, title)

    @property
    def lines(self) -> tuple[Line, ...]:
        return tuple(chain.from_iterable(section.lines for section in self.sections))

    @property
    def criteria(self) -> tuple[Line, ...]:
        acceptance = self.find_section(ACCEPTANCE)
        return () if acceptance is None else acceptance.items

    @property
    def task_numbers(self) -> frozenset[int]:
        tasks = self.find_section(TASKS)
        lines = () if tasks is None else tasks.lines
        found = filter(None, (TASK.fullmatch(line.text) for line in lines))
        return frozenset(int(match['number']) for match in found)


class Opening(DTO, frozen=True, kw_only=True, gc=False):
    id: str
    title: str
    case_ids: tuple[str, ...]
