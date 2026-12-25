"""The detectors for a secret that a prefix, a header or an address gives away."""

import re
from dataclasses import dataclass
from itertools import chain
from typing import TYPE_CHECKING

from red_thread_core.redaction.hits import Hit
from red_thread_core.redaction.syntax import REFERENCE

if TYPE_CHECKING:
    from collections.abc import Iterator

NAMED_GROUP = 'secret'
ANYTHING = re.compile('')
MIXED = r'(?=[^\s"\'`,;]{0,200}?\d)(?=[^\s"\'`,;]{0,200}?[A-Za-z])'


def choose_group(pattern: re.Pattern[str]) -> str | int:
    if NAMED_GROUP in pattern.groupindex:
        return NAMED_GROUP
    return min(pattern.groups, 1)


@dataclass(slots=True, kw_only=True, frozen=True)
class Detector:
    label: str
    patterns: tuple[re.Pattern[str], ...]
    hint: re.Pattern[str] = ANYTHING

    def find(self, text: str) -> Iterator[Hit]:
        patterns = self.patterns if self.hint.search(text) else ()
        for match in chain.from_iterable(pattern.finditer(text) for pattern in patterns):
            start, end = match.span(choose_group(match.re))
            if start >= 0:
                yield Hit(start=start, end=end, label=self.label)


FIXED_PREFIXES = (
    Detector(label='github-token', patterns=(re.compile(r'\bgithub_pat_\w{20,}'),)),
    Detector(
        label='stripe-access-key', patterns=(re.compile(r'\b[rs]k_(?:live|test)_[A-Za-z0-9]{16,}'),)
    ),
    Detector(label='api-key', patterns=(re.compile(r'\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}'),)),
    Detector(label='google-api-key', patterns=(re.compile(r'\bAIza[\w-]{35}(?![\w-])'),)),
    Detector(label='npm-tokens', patterns=(re.compile(r'\bnpm_[A-Za-z0-9]{36}(?!\w)'),)),
    Detector(label='hugging-face-token', patterns=(re.compile(r'\bhf_[A-Za-z0-9]{30,}(?!\w)'),)),
)

HEADERS = (
    Detector(label='bearer-token', patterns=(re.compile(r'\bBearer ([A-Za-z0-9._~+/-]{12,}=*)'),)),
    Detector(
        label='authorization-header',
        patterns=(
            re.compile(
                r'(?i)\bauthorization["\']?[ \t]*[:=][ \t]*\\?["\']?'
                r'(?:basic|token|bearer|apikey)[ \t]+'
                r'(?P<secret>(?=[\w.~+/-]{0,200}[\d=])[\w.~+/-]{8,}=*)'
            ),
        ),
    ),
)

ADDRESSES = (
    Detector(
        label='basic-auth-credentials',
        patterns=(
            re.compile(r'://[^/\s:@]{1,256}:([^@\s]{1,512})@'),
            re.compile(
                r'://(?:[^/\s:@]{1,256}@[^/\s:@]{1,256})?:'
                rf'(?P<secret>(?!{REFERENCE}){MIXED}[^@\s/]{{6,512}})@'
            ),
            re.compile(
                r'\bcurl\b(?:[^\n\\]|\\\n?){0,300}?\s(?:-u|--user)[ \t=]?[ \t]*["\']?'
                rf'[^\s:"\']{{1,64}}:(?P<secret>(?!{REFERENCE}){MIXED}[^\s"\']{{6,}})'
            ),
        ),
    ),
)
