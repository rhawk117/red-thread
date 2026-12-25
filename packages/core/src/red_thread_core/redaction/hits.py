"""What a detector found in a text, and the text written over it."""

import re
from bisect import bisect_left
from dataclasses import dataclass
from functools import reduce
from operator import attrgetter, itemgetter
from typing import TYPE_CHECKING

from red_thread_core.dto import DTO

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

type Span = tuple[int, int]

EDGE = re.compile(r'[\s"\'`]')
BOUNDARY = re.compile(r'[\s"\'`/:@=,;()<>\[\]{}\\]|(?<=\\)[nrt]')


class Hit(DTO, frozen=True, kw_only=True, gc=False):
    start: int
    end: int
    label: str

    @property
    def span(self) -> Span:
        return self.start, self.end

    @property
    def order(self) -> Span:
        return self.start, -self.end


class Redaction(DTO, frozen=True, kw_only=True, gc=False):
    text: str
    hits: int


@dataclass(slots=True, kw_only=True, frozen=True)
class Regions:
    spans: Sequence[Span]

    def meet(self, span: Span) -> bool:
        start, end = span
        following = bisect_left(self.spans, end, key=itemgetter(0))
        return following > 0 and self.spans[following - 1][1] > start


def is_edge(text: str, index: int) -> bool:
    return bool(EDGE.match(text, index))


def is_inside(text: str, index: int) -> bool:
    return not BOUNDARY.match(text, index)


def trim_edges(text: str, span: Span) -> Span:
    start, end = span
    while start < end and is_edge(text, start):
        start += 1
    while end > start and is_edge(text, end - 1):
        end -= 1
    return start, end


def grow_inside(text: str, span: Span) -> Span:
    start, end = span
    while start > 0 and is_inside(text, start - 1):
        start -= 1
    while end < len(text) and is_inside(text, end):
        end += 1
    return start, end


def widen_hit(text: str, hit: Hit) -> Hit:
    start, end = grow_inside(text, trim_edges(text, hit.span))
    return hit.replace_with(start=start, end=end)


def merge_hits(text: str, hits: Iterable[Hit]) -> list[Hit]:
    merged: list[Hit] = []
    for hit in sorted(hits, key=attrgetter('order')):
        last = merged[-1] if merged else Hit(start=0, end=0, label='')
        if hit.end <= last.end:
            continue

        widened = widen_hit(text, hit)
        if widened.start < last.end:
            merged[-1] = last.replace_with(end=widened.end)
            continue

        if widened.start < widened.end:
            merged.append(widened)
    return merged


def write_over(text: str, hit: Hit) -> str:
    return f'{text[: hit.start]}[REDACTED:{hit.label}]{text[hit.end :]}'


def write_over_all(text: str, hits: Sequence[Hit]) -> str:
    return reduce(write_over, reversed(hits), text)
