"""Backslashes for plain text, so that Markdown shows a character it would otherwise act on."""

import re
from dataclasses import dataclass
from itertools import chain, starmap
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable

SYMBOL = r'[!-/:-@\[-`{-~]'
ATTRIBUTE = r"""\s+[A-Za-z_:][\w.:-]*(?:\s*=\s*(?:[^\s"'=<>`]+|'[^']*'|"[^"]*"))?"""
TAG = rf'</?[A-Za-z][A-Za-z0-9-]*(?:{ATTRIBUTE})*\s*/?>|<(?:!--|!\[|!\w|\?)'
INERT = ','
URL = re.compile(r"""\b(?:https?://|www\.)[^\s<]*[^\s<?!.,:*_~'"]""")
LINE_START = re.compile(
    r'\s*(?:(?:#{1,6}|[-+*]|\d{1,9}[.)])(?=\s|$)|>|~(?=~~)|\[(?=[ xX]\]\s|.*\]:)'
    r'|(?P<rule>[-*_])(?:\s*(?P=rule)){2,}(?=\s*$))'
)
ESCAPED = re.compile(rf'\\(?P<symbol>{SYMBOL})')
ALONE = re.compile(rf'`|\\(?={SYMBOL}|$)|\](?=\()|&(?=#?\w+;)|(?={TAG})<')


@dataclass(slots=True, kw_only=True, frozen=True)
class Emphasis:
    opener: re.Pattern[str]
    closer: re.Pattern[str]

    def list_live(self, text: str) -> Iterable[int]:
        opening = [run.span() for run in self.opener.finditer(text)]
        closing = [run.span() for run in self.closer.finditer(text)]
        if not opening or not closing or closing[-1] <= opening[0]:
            return ()
        runs = (run for run in (*opening, *closing) if opening[0] <= run <= closing[-1])
        return chain.from_iterable(starmap(range, runs))


def create_emphasis(mark: str) -> Emphasis:
    return Emphasis(
        opener=re.compile(rf'(?<![^\W_])(?<!{mark}){mark}+(?=[^\s{mark}])|{mark}+(?=\w)'),
        closer=re.compile(rf'(?<=[^\s{mark}]){mark}+(?!{mark}|[^\W_])|(?<=\w){mark}+'),
    )


EMPHASES = (
    create_emphasis(r'\*'),
    create_emphasis('~'),
    Emphasis(opener=re.compile(r'(?<!\w)_+(?=[^\s_])'), closer=re.compile(r'(?<=[^\s_])_+(?!\w)')),
)


def mask(text: str) -> str:
    return INERT * len(text)


def mask_match(found: re.Match[str]) -> str:
    return mask(found[0])


def mask_urls(text: str) -> str:
    return URL.sub(mask_match, text)


def find_live(masked: str) -> frozenset[int]:
    starting = LINE_START.match(masked)
    first = () if starting is None else (starting.end() - 1,)
    alone = (found.start() for found in ALONE.finditer(masked))
    paired = chain.from_iterable(emphasis.list_live(masked) for emphasis in EMPHASES)
    return frozenset((*first, *alone, *paired))


def unescape(text: str) -> str:
    return ESCAPED.sub(r'\g<symbol>', text)


def escape(text: str, masked: str) -> str:
    slashes = dict.fromkeys(find_live(masked), '\\')
    return ''.join(f'{slashes.get(index, "")}{char}' for index, char in enumerate(text))
