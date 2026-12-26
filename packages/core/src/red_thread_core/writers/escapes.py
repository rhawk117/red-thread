"""Backslashes for plain text, so that Markdown shows a character it would otherwise act on."""

import re
from typing import TYPE_CHECKING

from red_thread_core.writers.autolinks import BRACKETED, INERT, end_links, mask_addresses
from red_thread_core.writers.emphasis import find_paired

if TYPE_CHECKING:
    from collections.abc import Mapping

SYMBOL = r'[!-/:-@\[-`{-~]'
ATTRIBUTE = r"""\s+[A-Za-z_:][\w.:-]*(?:\s*=\s*(?:[^\s"'=<>`]+|'[^']*'|"[^"]*"))?"""
TAG = rf'</?[A-Za-z][A-Za-z0-9-]*(?:{ATTRIBUTE})*\s*/?>|<(?:!--|!\[|!\w|\?)'
BACKSLASH = '\\'
LINE_START = re.compile(
    r'\s*(?:(?:#{1,6}|[-+*]|\d{1,9}[.)])(?=\s|$)|>|~(?=~~)|\[(?=[ xX]\]\s|.*\]:)'
    r'|(?P<rule>[-*_])(?:\s*(?P=rule)){2,}(?=\s*$))'
)
ALONE = re.compile(rf'`|\\(?={SYMBOL}|$)|\](?=\()|&(?=#?\w+;)|(?={TAG})<')


def mask(text: str) -> str:
    return f'<{INERT * (len(text) - 2)}>'


def mask_match(found: re.Match[str]) -> str:
    return mask(found[0])


def find_live(masked: str) -> frozenset[int]:
    starting = LINE_START.match(masked)
    first = () if starting is None else (starting.end() - 1,)
    alone = (found.start() for found in ALONE.finditer(masked))
    return find_paired(masked).union(first, alone)


def insert(text: str, marks: Mapping[int, str]) -> str:
    return ''.join(f'{marks.get(index, "")}{char}' for index, char in enumerate((*text, '')))


def escape(text: str, masked: str) -> str:
    plain = re.sub(BRACKETED, mask_match, masked)
    live = find_live(mask_addresses(plain))
    ends = end_links(plain, live)
    if not ends:
        return insert(text, dict.fromkeys(live, BACKSLASH))

    hidden = {index: mark.replace(BACKSLASH, INERT) for index, mark in ends.items()}
    return escape(insert(text, ends), insert(plain, hidden))
