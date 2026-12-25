"""Whether text bound for GitHub holds a secret, with the types in a code sample told apart."""

import re
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING

from red_thread_core.lines import find_fenced, number_lines, split_lines
from red_thread_core.redaction import write_over_all

from red_thread_plans.issues.errors import SecretInIssueError

if TYPE_CHECKING:
    from red_thread_core.lines import Line
    from red_thread_core.redaction import Hit, SecretPatterns

WORD = re.compile(r'\w+')
MODULE = re.compile(r'\b[a-z_]+\.(?=\w)')
TYPE_WORD = re.compile(
    r'[A-Z]{0,5}(?:[A-Z][a-z]+)+|(?:u?int|float|complex)\d{0,3}|[iuf]\d{1,3}'
    r'|any|array|bool|boolean|byte|bytes|callable|char|date|datetime|dict|double|error|frozenset'
    r'|integer|list|long|map|never|null|number|object|rune|set|short|str|string|time|timedelta'
    r'|tuple|type|undefined|unknown|void'
)
TICK = '`'


def is_type(text: str) -> bool:
    words = WORD.findall(MODULE.sub('', text))
    return bool(words) and all(map(TYPE_WORD.fullmatch, words))


def is_annotation(text: str, hit: Hit) -> bool:
    is_annotated = text[: hit.start].rstrip().endswith(':')
    return is_annotated and is_type(text[hit.start : hit.end])


def is_in_code_span(text: str, hit: Hit) -> bool:
    return text.count(TICK, 0, hit.start) % 2 == 1


@dataclass(slots=True, kw_only=True, frozen=True)
class SecretPolicy:
    label: str
    text: str
    patterns: SecretPatterns

    def scrub_spans(self) -> str:
        located = self.patterns.locate(self.text)
        spanning = [hit for hit in located if '\n' in self.text[hit.start : hit.end]]
        return write_over_all(self.text, spanning)

    def scrub_line(self, line: Line, *, is_fenced: bool) -> str:
        text = line.text
        hits = [
            hit
            for hit in self.patterns.locate(text)
            if not (is_annotation(text, hit) and (is_fenced or is_in_code_span(text, hit)))
        ]
        return write_over_all(text, hits)

    @property
    def scrubbed(self) -> tuple[str, ...]:
        held = Counter(split_lines(self.text))
        lines = number_lines(split_lines(self.scrub_spans()), 1)
        fenced = find_fenced(lines)
        cleaned = Counter(self.scrub_line(line, is_fenced=line.number in fenced) for line in lines)
        return tuple((cleaned - held).elements())

    def get_secret_problem(self) -> SecretInIssueError | None:
        if scrubbed := self.scrubbed:
            return SecretInIssueError(label=self.label, scrubbed=scrubbed)
        return None
