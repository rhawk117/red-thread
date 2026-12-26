"""A text as numbered lines, cut into parts at the lines that start with a mark."""

import re
from itertools import accumulate, compress, pairwise
from typing import TYPE_CHECKING

from red_thread_core.dto import DTO

if TYPE_CHECKING:
    from collections.abc import Sequence

FENCE = r'(?P<mark>`{3,}|~{3,})(?P<info>.*)'
CODE_FENCE = re.compile(rf'\s*{FENCE}')
OPENING_FENCE = re.compile(rf'\s*(?:(?:[-*+]|\d+[.)])\s+)*{FENCE}')


class Line(DTO, frozen=True, kw_only=True, gc=False):
    number: int
    text: str

    @property
    def is_blank(self) -> bool:
        return not self.text.strip()

    @property
    def mark(self) -> str:
        return self.text.strip()


class Cut(DTO, frozen=True, kw_only=True, gc=False):
    head: Line
    body: tuple[Line, ...]


class Cuts(DTO, frozen=True, kw_only=True, gc=False):
    preamble: tuple[Line, ...]
    parts: tuple[Cut, ...]


def split_lines(text: str) -> list[str]:
    folded = text.replace('\r\n', '\n')
    return folded.removesuffix('\n').split('\n') if folded else []


def number_lines(lines: Sequence[str], start: int) -> tuple[Line, ...]:
    return tuple(Line(number=number, text=text) for number, text in enumerate(lines, start))


def follow_fence(opened: str, text: str) -> str:
    line = CODE_FENCE if opened else OPENING_FENCE
    fence = line.fullmatch(text)
    if fence is None:
        return opened

    mark, info = str(fence['mark']), str(fence['info']).strip()
    if not opened:
        return '' if mark.startswith('`') and '`' in info else mark

    return opened if info or not mark.startswith(opened) else ''


def trace_fences(lines: Sequence[Line]) -> tuple[str, ...]:
    return tuple(accumulate((line.text for line in lines), follow_fence, initial=''))


def find_fenced(lines: Sequence[Line]) -> frozenset[int]:
    around = pairwise(trace_fences(lines))
    return frozenset(line.number for line in compress(lines, map(any, around)))


def find_enclosed(lines: Sequence[Line]) -> frozenset[int]:
    return frozenset(line.number for line in compress(lines, trace_fences(lines)))


def find_open_fence(lines: Sequence[Line]) -> Line | None:
    traced = trace_fences(lines)
    if not traced[-1]:
        return None

    opens = (not before and bool(after) for before, after in pairwise(traced))
    return tuple(compress(lines, opens))[-1]


def cut_at(lines: tuple[Line, ...], mark: str, passed: frozenset[int] = frozenset()) -> Cuts:
    marked = (line.text.startswith(mark) and line.number not in passed for line in lines)
    starts = list(compress(range(len(lines)), marked))
    parts = tuple(
        Cut(head=lines[start], body=lines[start + 1 : end])
        for start, end in pairwise((*starts, len(lines)))
    )
    first = starts[0] if starts else len(lines)
    return Cuts(preamble=lines[:first], parts=parts)


def trim(lines: tuple[Line, ...]) -> tuple[Line, ...]:
    filled = [index for index, line in enumerate(lines) if not line.is_blank]
    if not filled:
        return ()
    return lines[filled[0] : filled[-1] + 1]
