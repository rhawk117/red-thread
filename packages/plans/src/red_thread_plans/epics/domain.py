"""An epic: the frontmatter the scripts read and write, and the tickets its body lists."""

import re
from datetime import date
from itertools import chain

import msgspec
from red_thread_casefile.domain import Filled
from red_thread_core.dto import DTO
from red_thread_core.lines import Line

from red_thread_plans.domain import Section, Status, find_section

EPIC_FILE = 'epic.md'
NON_GOALS = 'Non-goals'
TICKETS = 'Tickets'
TICKET_HEADING = '### '
SLUG = re.compile(r'[a-z][a-z0-9]*(?:-[a-z0-9]+)*')


class EpicFrontmatter(DTO, frozen=True, kw_only=True, forbid_unknown_fields=True, gc=False):
    id: str
    title: str
    status: Status = 'draft'
    revision: int = 1
    created: date
    head: str | None = None
    base: Filled
    cases: dict[str, str] = msgspec.field(default_factory=dict)
    issue: str | None = None

    @property
    def label(self) -> str:
        return f'epic {self.id}'

    @property
    def is_done(self) -> bool:
        return self.status == 'done'


class TicketFields(DTO, frozen=True, kw_only=True, forbid_unknown_fields=True, gc=False):
    delivers: Filled
    why: Filled
    worktree: Filled
    owns: tuple[str, ...]
    after: tuple[str, ...] = ()
    plan: str | None = None
    dropped: Filled | None = None


class EpicTicket(DTO, frozen=True, kw_only=True, gc=False):
    slug: str
    line: int
    delivers: Line
    why: Line
    worktree: str
    owns: tuple[str, ...]
    after: tuple[str, ...] = ()
    plan: str | None = None
    dropped: str | None = None

    @property
    def label(self) -> str:
        return f'ticket {self.slug}'

    @property
    def lines(self) -> tuple[Line, ...]:
        reason = Line(number=self.line, text=self.dropped or '')
        return (self.delivers, self.why, reason)


class TicketFault(DTO, frozen=True, kw_only=True, gc=False):
    slug: str
    line: int
    reason: str


class EpicDocument(DTO, frozen=True, kw_only=True, gc=False):
    frontmatter: EpicFrontmatter
    sections: tuple[Section, ...] = ()
    tickets: tuple[EpicTicket, ...] = ()
    faults: tuple[TicketFault, ...] = ()
    stray_ticket_line: Line | None = None
    stray: Line | None = None

    def find_section(self, title: str) -> Section | None:
        return find_section(self.sections, title)

    @property
    def is_fully_read(self) -> bool:
        return self.stray_ticket_line is None and not self.faults

    @property
    def unread_slugs(self) -> frozenset[str]:
        faulty = frozenset(fault.slug for fault in self.faults)
        if self.stray_ticket_line is None:
            return faulty

        named = chain.from_iterable(ticket.after for ticket in self.tickets)
        return faulty.union(named).difference(ticket.slug for ticket in self.tickets)

    @property
    def live(self) -> tuple[EpicTicket, ...]:
        return tuple(ticket for ticket in self.tickets if ticket.dropped is None)

    @property
    def dropped(self) -> tuple[EpicTicket, ...]:
        return tuple(ticket for ticket in self.tickets if ticket.dropped is not None)

    @property
    def prose(self) -> tuple[Line, ...]:
        shown = (section for section in self.sections if section.title != TICKETS)
        return tuple(line for section in shown for line in section.lines)


class EpicOpening(DTO, frozen=True, kw_only=True, gc=False):
    id: str
    title: str
    base: str
    case_ids: tuple[str, ...]


class Claim(DTO, frozen=True, kw_only=True, gc=False):
    worktree: str
    ticket: str
    owned: str
