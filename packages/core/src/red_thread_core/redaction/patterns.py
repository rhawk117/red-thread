"""Every detector run over one text, and the secrets they found written over."""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from red_thread_core.redaction.assignments import (
    ASSIGNMENTS,
    KEYWORD_LABEL,
    LIBRARY_ASSIGNMENTS,
    NEXT_LINES,
)
from red_thread_core.redaction.detectors import ADDRESSES, FIXED_PREFIXES, HEADERS
from red_thread_core.redaction.hits import Hit, Redaction, Regions, merge_hits, write_over_all
from red_thread_core.redaction.keys import PRIVATE_KEYS
from red_thread_core.redaction.library import create_library_detectors
from red_thread_core.redaction.syntax import drop_annotations

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from red_thread_core.redaction.detectors import Detector

MARKER = re.compile(r'\[REDACTED:[a-z0-9-]+\]')
TOKEN = re.compile(r'[^\s"\'`/:@=,;()<>\[\]{}\\]{8,}')
DIGIT = re.compile(r'\d')
SENTENCE_END = '.!?'


def find_repeats(text: str, hits: Sequence[Hit]) -> Iterator[Hit]:
    named = (text[hit.start : hit.end] for hit in hits if hit.label == KEYWORD_LABEL)
    values = frozenset(value.rstrip(SENTENCE_END) for value in named if DIGIT.search(value))
    if not values:
        return

    for match in TOKEN.finditer(text):
        value = match.group().rstrip(SENTENCE_END)
        if value in values:
            yield Hit(start=match.start(), end=match.start() + len(value), label=KEYWORD_LABEL)


@dataclass(slots=True, kw_only=True, frozen=True)
class SecretPatterns:
    detectors: tuple[Detector, ...]

    def find_hits(self, text: str) -> Iterator[Hit]:
        written_over = Regions(spans=tuple(match.span() for match in MARKER.finditer(text)))
        for detector in self.detectors:
            for hit in detector.find(text):
                if not written_over.meet(hit.span):
                    yield hit

    def locate(self, text: str) -> list[Hit]:
        hits = drop_annotations(text, merge_hits(text, self.find_hits(text)))
        return merge_hits(text, (*hits, *find_repeats(text, hits)))

    def scrub(self, text: str) -> Redaction:
        hits = self.locate(text)
        return Redaction(text=write_over_all(text, hits), hits=len(hits))

    def scrub_text(self, text: str) -> str:
        return self.scrub(text).text


def create_secret_patterns() -> SecretPatterns:
    return SecretPatterns(
        detectors=(
            PRIVATE_KEYS,
            *FIXED_PREFIXES,
            *HEADERS,
            *ADDRESSES,
            ASSIGNMENTS,
            LIBRARY_ASSIGNMENTS,
            NEXT_LINES,
            *create_library_detectors(),
        )
    )
