"""A ticket as its issue states it, and the briefs its tasks are handed out with."""

import re
from datetime import date
from pathlib import Path
from typing import Literal

from red_thread_casefile.domain import Filled
from red_thread_core.dto import DTO
from red_thread_core.lines import Line

from red_thread_plans.domain import Section
from red_thread_plans.fields import ISSUE_URL
from red_thread_plans.issues.schemas import TicketStamp

type BriefSchema = Literal['red-thread/brief@1']

BRIEF_SCHEMA: BriefSchema = 'red-thread/brief@1'
TICKET_FILE = 'ticket.md'
BRIEF_SUFFIX = '.md'
TASK_NAME = re.compile(r'T(?P<number>[1-9]\d*)')
ISSUE_NUMBER = re.compile(r'#?(?P<number>[1-9]\d*)')


def name_task(number: int) -> str:
    return f'T{number}'


def count_task(name: str) -> int:
    named = TASK_NAME.fullmatch(name)
    return 0 if named is None else int(named['number'])


class TicketFrontmatter(DTO, frozen=True, kw_only=True, forbid_unknown_fields=True, gc=False):
    issue: str
    title: str
    read: date


class Ticket(DTO, frozen=True, kw_only=True, gc=False):
    issue: str
    title: str
    body: str
    stamp: TicketStamp
    criteria: tuple[str, ...]

    @property
    def number(self) -> int:
        linked = ISSUE_URL.fullmatch(self.issue)
        return 0 if linked is None else int(linked['number'])


class BriefFrontmatter(DTO, frozen=True, kw_only=True, forbid_unknown_fields=True, gc=False):
    schema: BriefSchema = BRIEF_SCHEMA
    ticket: int
    revision: int
    task: str
    title: str
    head: str | None = None
    depends_on: tuple[str, ...] = ()
    owns: tuple[str, ...] = ()
    meets: tuple[int, ...] = ()
    acceptance: tuple[Filled, ...] = ()
    verify: Filled | None = None
    agent: str | None = None
    skills: tuple[str, ...] = ()
    mcp_tools: tuple[str, ...] = ()


class Brief(DTO, frozen=True, kw_only=True, gc=False):
    name: str
    frontmatter: BriefFrontmatter
    sections: tuple[Section, ...] = ()
    stray: Line | None = None


class Pulled(DTO, frozen=True, kw_only=True, gc=False):
    path: Path
    ticket: Ticket
    before: Ticket | None = None
    is_as_written: bool = True
    waits_for: tuple[str, ...] = ()
    names: tuple[str, ...] = ()


class BriefSet(DTO, frozen=True, kw_only=True, gc=False):
    ticket: Ticket
    briefs: tuple[Brief, ...]

    @property
    def by_name(self) -> dict[str, Brief]:
        return {brief.name: brief for brief in self.briefs}

    @property
    def graph(self) -> dict[str, tuple[str, ...]]:
        briefs = self.by_name
        return {
            name: tuple(other for other in brief.frontmatter.depends_on if other in briefs)
            for name, brief in briefs.items()
        }
