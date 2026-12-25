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
)
from red_thread_plans.errors import PlanShapeError

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from red_thread_core.codec import Codec
    from red_thread_core.lines import Cut

    from red_thread_plans.domain import Outline

LIGHTS_FIELD = '$.lights'
LIGHTS_HINT = (
    'write lights: "on" or lights: "off" with the quotes, because YAML reads a bare on or off'
    ' as true or false'
)
FENCE_REASONS = FenceReasons(
    no_opening='it does not open with a --- line',
    no_closing='its frontmatter has no closing --- line',
)
RISK_HEAD = re.compile(r'- (?P<name>R[1-9]\d*): (?P<subject>.+)')
RISK_FIELD = re.compile(r'- (?P<part>signal|tasks|handling): (?P<text>.+)')


def cut_sections(lines: tuple[Line, ...]) -> tuple[Section, ...]:
    return tuple(
        Section(
            title=cut.head.text.removeprefix(HEADING).strip(),
            number=cut.head.number,
            lines=cut.body,
        )
        for cut in cut_at(lines, HEADING, find_fenced(lines)).parts
    )


def fold_lines(lines: Iterable[Line]) -> str:
    return squeeze(' '.join(line.text for line in lines))


class RiskField(DTO, frozen=True, kw_only=True, gc=False):
    part: str
    text: str
    line: int


class RiskBlock(DTO, frozen=True, kw_only=True, gc=False):
    risk: Risk | None = None
    stray: Line | None = None


def find_listed(lines: Iterable[Line], read: frozenset[int] = frozenset()) -> Line | None:
    listed = (line for line in lines if LISTED.fullmatch(line.text))
    return next((line for line in listed if line.number not in read), None)


def read_risk_field(cut: Cut) -> RiskField | None:
    field = RISK_FIELD.fullmatch(fold_lines((cut.head, *cut.body)))
    if field is None:
        return None
    return RiskField(part=field['part'], text=field['text'], line=cut.head.number)


def read_risk(cut: Cut) -> RiskBlock:
    nested = tuple(line.replace_with(text=line.mark) for line in cut.body)
    parts = cut_at(nested, ITEM)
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
    return RiskBlock(risk=risk, stray=None if risk.missing else find_listed(cut.body, read))


def read_risks(sections: Sequence[Section]) -> tuple[RiskBlock, ...]:
    section = find_section(sections, RISKS)
    cuts = cut_at(() if section is None else section.lines, ITEM)
    return (RiskBlock(stray=find_listed(cuts.preamble)), *map(read_risk, cuts.parts))


def explain_shape(error: MalformedDocumentError) -> PlanShapeError:
    reason = error.reason
    hint = LIGHTS_HINT if LIGHTS_FIELD in reason else None
    return PlanShapeError(reason=reason, hint=hint)


def decode_frontmatter(codec: Codec, text: str) -> Frontmatter | PlanShapeError:
    decoded = codec.decode(text, Frontmatter)
    if isinstance(decoded, MalformedDocumentError):
        return explain_shape(decoded)

    return decoded


class Halves(DTO, frozen=True, kw_only=True, gc=False):
    front: str
    sections: tuple[Section, ...]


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

    return Halves(front='\n'.join(('', *split.front)), sections=cut_sections(body))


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
    )


def write_scaffold(fields: str, title: str, outline: Outline) -> str:
    headings = '\n'.join(f'{HEADING}{section}\n' for section in outline.sections)
    return f'{FENCE}\n{fields}{FENCE}\n\n# {title}\n\n{headings}'


def write_plan(codec: Codec, frontmatter: Frontmatter, outline: Outline) -> str:
    return write_scaffold(codec.encode_text(frontmatter), frontmatter.title, outline)
