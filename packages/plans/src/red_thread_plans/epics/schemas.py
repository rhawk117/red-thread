"""Epic text both ways: its frontmatter, and each ticket as a heading over a fenced block."""

from typing import TYPE_CHECKING

from red_thread_core.errors import MalformedDocumentError
from red_thread_core.lines import Line, cut_at, find_fenced, trim
from red_thread_core.util import squeeze

from red_thread_plans.domain import find_section
from red_thread_plans.epics.domain import (
    TICKET_HEADING,
    TICKETS,
    EpicDocument,
    EpicFrontmatter,
    EpicTicket,
    TicketFault,
    TicketFields,
)
from red_thread_plans.epics.errors import EpicShapeError
from red_thread_plans.errors import PlanShapeError
from red_thread_plans.hints import EPIC_HINTS, explain_fault, suggest_fix
from red_thread_plans.schemas import split_document, write_scaffold

if TYPE_CHECKING:
    from red_thread_core.codec import Codec
    from red_thread_core.lines import Cut, Cuts

    from red_thread_plans.domain import Outline, Section

BLOCK_OPEN = '```yaml'
BLOCK_CLOSE = '```'
NO_BLOCK = 'its heading is not followed by one closed ```yaml block with nothing after it'


def unwrap_block(lines: tuple[Line, ...]) -> str | None:
    held = trim(lines)
    texts = [line.text.rstrip() for line in held]
    fences = [index for index, text in enumerate(texts) if text.startswith(BLOCK_CLOSE)]
    if fences != [0, len(texts) - 1]:
        return None

    opening, *block, closing = texts
    if (opening, closing) != (BLOCK_OPEN, BLOCK_CLOSE):
        return None

    above = '\n' * held[0].number
    return above + '\n'.join(block)


def read_ticket(codec: Codec, cut: Cut) -> EpicTicket | TicketFault:
    slug = cut.head.text.removeprefix(TICKET_HEADING).strip()
    line = cut.head.number
    block = unwrap_block(cut.body)
    if block is None:
        return TicketFault(slug=slug, line=line, reason=NO_BLOCK)

    fields = codec.decode(block, TicketFields)
    if isinstance(fields, MalformedDocumentError):
        return TicketFault(slug=slug, line=line, reason=fields.reason)

    dropped = None if fields.dropped is None else squeeze(fields.dropped)
    return EpicTicket(
        slug=slug,
        line=line,
        delivers=Line(number=line, text=squeeze(fields.delivers)),
        why=Line(number=line, text=squeeze(fields.why)),
        worktree=fields.worktree,
        owns=fields.owns,
        after=fields.after,
        plan=fields.plan,
        dropped=dropped,
    )


def cut_tickets(sections: tuple[Section, ...]) -> Cuts:
    section = find_section(sections, TICKETS)
    lines = () if section is None else section.lines
    return cut_at(lines, TICKET_HEADING, find_fenced(lines))


def read_epic(codec: Codec, text: str) -> EpicDocument | EpicShapeError:
    halves = split_document(text)
    if isinstance(halves, PlanShapeError):
        return EpicShapeError(reason=halves.reason, hint=halves.hint)

    frontmatter = codec.decode(halves.front, EpicFrontmatter)
    if isinstance(frontmatter, MalformedDocumentError):
        fault = explain_fault(codec, halves.front, frontmatter.reason)
        return EpicShapeError(reason=fault.reason, hint=suggest_fix(EPIC_HINTS, fault.key))

    cuts = cut_tickets(halves.sections)
    read = tuple(read_ticket(codec, cut) for cut in cuts.parts)
    return EpicDocument(
        frontmatter=frontmatter,
        sections=halves.sections,
        tickets=tuple(ticket for ticket in read if isinstance(ticket, EpicTicket)),
        faults=tuple(fault for fault in read if isinstance(fault, TicketFault)),
        stray_ticket_line=next(iter(trim(cuts.preamble)), None),
        stray=halves.stray,
    )


def write_epic(codec: Codec, frontmatter: EpicFrontmatter, outline: Outline) -> str:
    return write_scaffold(codec.encode_text(frontmatter), frontmatter.title, outline)
