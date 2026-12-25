"""Plan text both ways: the frontmatter as YAML between fences, and the body cut into sections."""

import re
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
    Frontmatter,
    PlanDocument,
    Risk,
    Section,
    find_section,
    list_open_pairs,
)
from red_thread_plans.errors import PlanShapeError
from red_thread_plans.hints import PLAN_HINTS, explain_fault, suggest_fix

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
NESTED_ITEM = re.compile(rf'(?=\s){LISTED.pattern}')
NO_RISK = re.compile(r'none(?:[.:,].*)?', re.IGNORECASE)
WHOLE_NO_RISK = re.compile(r'none[.:,]?\s*', re.IGNORECASE)
RISK_OPENING = re.compile(
    r'\s*(?:#{1,6}\s'
    r'|(?:[*_`>]+\s*)?R\d+(?:[*_`]*\s*(?:[:\u2013\u2014]|-\s)|\*\*|__|\.\s)).*',
    re.IGNORECASE,
)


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


def is_marked(line: Line) -> bool:
    return any(mark.fullmatch(line.text) for mark in (LISTED, RISK_OPENING))


def opens_block(before: Line, after: Line) -> bool:
    if after.is_blank:
        return False

    is_apart = before.is_blank or WHOLE_NO_RISK.fullmatch(before.text) is not None
    return is_apart or is_marked(after)


def find_loose(
    lines: tuple[Line, ...], fenced: frozenset[int], allowed: re.Pattern[str]
) -> Line | None:
    pairs = list_open_pairs(lines, fenced)
    opened = (after for before, after in pairs if opens_block(before, after))
    return next((line for line in opened if not allowed.fullmatch(line.text)), None)


def find_unread(lines: Iterable[Line], read: frozenset[int]) -> Line | None:
    listed = (line for line in lines if LISTED.fullmatch(line.text))
    return next((line for line in listed if line.number not in read), None)


def read_risk_field(cut: Cut) -> RiskField | None:
    field = RISK_FIELD.fullmatch(fold_lines((cut.head, *cut.body)))
    if field is None:
        return None
    return RiskField(part=field['part'], text=field['text'], line=cut.head.number)


def read_risk(cut: Cut, fenced: frozenset[int]) -> RiskBlock:
    loose = find_loose((cut.head, *cut.body), fenced, NESTED_ITEM)
    held = (line for line in cut.body if loose is None or line.number < loose.number)
    body = tuple(line.replace_with(text=line.mark) for line in held)
    parts = cut_at(body, ITEM)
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
    stray = find_unread(body, read) or loose
    return RiskBlock(risk=risk, stray=None if risk.missing else stray)


def read_risks(sections: Sequence[Section]) -> tuple[RiskBlock, ...]:
    section = find_section(sections, RISKS)
    lines = () if section is None else section.lines
    cuts, fenced = cut_at(lines, ITEM), find_fenced(lines)
    above = find_loose((BLANK, *cuts.preamble), fenced, NO_RISK)
    return (RiskBlock(stray=above), *(read_risk(cut, fenced) for cut in cuts.parts))


def decode_frontmatter(codec: Codec, text: str) -> Frontmatter | PlanShapeError:
    decoded = codec.decode(text, Frontmatter)
    if isinstance(decoded, MalformedDocumentError):
        fault = explain_fault(codec, text, decoded.reason)
        return PlanShapeError(reason=fault.reason, hint=suggest_fix(PLAN_HINTS, fault.key))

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
