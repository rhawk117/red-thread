"""Plan text both ways: the frontmatter as YAML between fences, and the body cut into sections."""

import re
from itertools import pairwise
from typing import TYPE_CHECKING

from red_thread_core.dto import DTO
from red_thread_core.errors import MalformedDocumentError
from red_thread_core.frontmatter import FENCE, FenceReasons, FrontSplit, split_frontmatter
from red_thread_core.lines import (
    Line,
    cut_at,
    find_fenced,
    find_open_fence,
    number_lines,
    split_lines,
)
from red_thread_core.util import squeeze

from red_thread_plans.domain import (
    HEADING,
    ITEM,
    LISTED,
    RISKS,
    SUBHEADING,
    Frontmatter,
    PlanDocument,
    Risk,
    Section,
    find_section,
    list_item_lines,
)
from red_thread_plans.errors import PlanShapeError
from red_thread_plans.hints import explain_fault

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from red_thread_core.codec import Codec
    from red_thread_core.lines import Cut

    from red_thread_plans.domain import Outline

TITLE_HEADING = '# '
BLANK = Line(number=0, text='')
FENCE_REASONS = FenceReasons(
    no_opening='it does not open with a --- line',
    no_closing='its frontmatter has no closing --- line',
)
RISK_HEAD = re.compile(r'- (?P<name>R[1-9]\d*): (?P<subject>.+)')
RISK_FIELD = re.compile(r'- (?P<part>signal|tasks|handling): (?P<text>.+)')
NO_RISK = re.compile(r'none(?:[.:,].*)?', re.IGNORECASE)


def create_section(cut: Cut) -> Section:
    title = cut.head.text.removeprefix(HEADING).strip()
    return Section(title=title, number=cut.head.number, lines=cut.body)


def find_stray(preamble: Iterable[Line]) -> Line | None:
    written = (line for line in preamble if not line.is_blank)
    first = next(written, None)
    if first is None or not first.text.startswith(TITLE_HEADING):
        return first

    return next(written, None)


def fold_lines(lines: Iterable[Line]) -> str:
    return squeeze(' '.join(line.text for line in lines))


class RiskField(DTO, frozen=True, kw_only=True, gc=False):
    part: str
    text: str
    line: int


class RiskBlock(DTO, frozen=True, kw_only=True, gc=False):
    risk: Risk | None = None
    stray: Line | None = None


def opens_block(before: Line, after: Line) -> bool:
    if after.is_blank:
        return False

    is_marked = LISTED.fullmatch(after.text) or SUBHEADING.fullmatch(after.text)
    return before.is_blank or is_marked is not None


def find_loose(lines: Iterable[Line]) -> Line | None:
    opened = (after for before, after in pairwise((BLANK, *lines)) if opens_block(before, after))
    return next((line for line in opened if not NO_RISK.fullmatch(line.text)), None)


def find_unread(lines: Iterable[Line], read: frozenset[int]) -> Line | None:
    listed = (line for line in lines if LISTED.fullmatch(line.text))
    return next((line for line in listed if line.number not in read), None)


def read_risk_field(cut: Cut) -> RiskField | None:
    field = RISK_FIELD.fullmatch(fold_lines((cut.head, *cut.body)))
    if field is None:
        return None
    return RiskField(part=field['part'], text=field['text'], line=cut.head.number)


def read_risk(cut: Cut) -> RiskBlock:
    _, *body = list_item_lines(cut)
    parts = cut_at(tuple(line.replace_with(text=line.mark) for line in body), ITEM)
    head = RISK_HEAD.fullmatch(fold_lines((cut.head, *parts.preamble)))
    if head is None:
        return RiskBlock(stray=cut.head)

    fields = [field for field in map(read_risk_field, parts.parts) if field is not None]
    first = {field.part: field for field in reversed(fields)}
    risk = Risk(
        name=head['name'],
        line=cut.head.number,
        subject=head['subject'],
        parts={part: field.text for part, field in first.items()},
    )
    read = frozenset(field.line for field in first.values())
    stray = find_unread(body, read) or next(iter(cut.body[len(body) :]), None)
    return RiskBlock(risk=risk, stray=None if risk.missing else stray)


def read_risks(sections: Sequence[Section]) -> tuple[RiskBlock, ...]:
    section = find_section(sections, RISKS)
    cuts = cut_at(() if section is None else section.lines, ITEM)
    return (RiskBlock(stray=find_loose(cuts.preamble)), *map(read_risk, cuts.parts))


def decode_frontmatter(codec: Codec, text: str) -> Frontmatter | PlanShapeError:
    decoded = codec.decode(text, Frontmatter)
    if isinstance(decoded, MalformedDocumentError):
        fault = explain_fault(codec, text, decoded.reason)
        return PlanShapeError(reason=fault.reason, hint=fault.hint)

    return decoded


class Halves(DTO, frozen=True, kw_only=True, gc=False):
    front: str
    sections: tuple[Section, ...]
    stray: Line | None = None


def describe_open_fence(opening: Line) -> PlanShapeError:
    return PlanShapeError(
        reason=f'the code block that opens on line {opening.number} never closes',
        hint='End it with a line that holds the same fence and nothing else',
    )


def split_document(text: str) -> Halves | PlanShapeError:
    lines = split_lines(text)
    split = split_frontmatter(lines)
    if not isinstance(split, FrontSplit):
        return PlanShapeError(reason=FENCE_REASONS.explain(split))

    body = number_lines(lines[split.closing + 1 :], split.closing + 2)
    opening = find_open_fence(body)
    if opening is not None:
        return describe_open_fence(opening)

    cuts = cut_at(body, HEADING, find_fenced(body))
    return Halves(
        front='\n'.join(('', *split.front)),
        sections=tuple(map(create_section, cuts.parts)),
        stray=find_stray(cuts.preamble),
    )


def read_plan(codec: Codec, text: str) -> PlanDocument | PlanShapeError:
    halves = split_document(text)
    if isinstance(halves, PlanShapeError):
        return halves

    frontmatter = decode_frontmatter(codec, halves.front)
    if isinstance(frontmatter, PlanShapeError):
        return frontmatter

    sections = halves.sections
    blocks = read_risks(sections)
    return PlanDocument(
        frontmatter=frontmatter,
        sections=sections,
        risks=tuple(block.risk for block in blocks if block.risk is not None),
        stray_risk_lines=tuple(block.stray for block in blocks if block.stray is not None),
        stray=halves.stray,
    )


def write_scaffold(fields: str, title: str, outline: Outline) -> str:
    headings = '\n'.join(f'{HEADING}{section}\n' for section in outline.sections)
    return f'{FENCE}\n{fields}{FENCE}\n\n# {title}\n\n{headings}'


def write_plan(codec: Codec, frontmatter: Frontmatter, outline: Outline) -> str:
    return write_scaffold(codec.encode_text(frontmatter), frontmatter.title, outline)
