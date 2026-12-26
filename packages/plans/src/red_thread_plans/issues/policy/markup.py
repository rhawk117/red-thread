"""HTML in a body's prose: a tag outside code, which GitHub drops or acts on and never shows."""

import re
from dataclasses import dataclass
from itertools import chain, groupby
from typing import TYPE_CHECKING

from red_thread_core.lines import find_fenced, number_lines, split_lines
from red_thread_core.util import squeeze
from red_thread_core.writers.autolinks import BARE, BRACKETED
from red_thread_core.writers.escapes import SYMBOL, TAG

from red_thread_plans.issues.errors import TagInIssueError

if TYPE_CHECKING:
    from red_thread_core.lines import Line

QUOTE = re.compile(r'^ {0,3}> ?', re.MULTILINE)
LIST_OR_HEADING = r'(?:[-+*]|#{1,6}|\d{1,9}[.)])(?=\s)'
RULE = r'(?:-+|=+|\*{3,}|_{3,})[ \t]*\n'
NEW_BLOCK = rf'\n\s*(?:\n|>|<[/!?A-Za-z]|{LIST_OR_HEADING}|{RULE})'
CODE_SPAN = rf'(?P<ticks>`+)(?!`)(?:(?!{NEW_BLOCK}).)+?(?<!`)(?P=ticks)(?!`)'
ADDRESS = rf'{BRACKETED}|{BARE}(?P<cut>{TAG})?'
MARKUP = re.compile(rf'{ADDRESS}|\\(?P<symbol>{SYMBOL})|{CODE_SPAN}|`+|(?P<tag>{TAG})', re.DOTALL)


def read_unfenced(line: Line, fenced: frozenset[int]) -> str:
    return '' if line.number in fenced else line.text


def is_quoted(text: str) -> bool:
    return QUOTE.match(text) is not None


def open_quote(block: str) -> tuple[str, ...]:
    return list_prose(QUOTE.sub('', block)) if is_quoted(block) else (block,)


def list_prose(text: str) -> tuple[str, ...]:
    lines = number_lines(split_lines(text), 1)
    fenced = find_fenced(lines)
    unfenced = (read_unfenced(line, fenced) for line in lines)
    blocks = ('\n'.join(held) for _, held in groupby(unfenced, is_quoted))
    return tuple(chain.from_iterable(map(open_quote, blocks)))


def list_tags(text: str) -> tuple[str, ...]:
    found = chain.from_iterable(map(MARKUP.finditer, list_prose(text)))
    tags = (match['tag'] or match['cut'] for match in found)
    return tuple(dict.fromkeys(squeeze(tag) for tag in tags if tag))


def drop_backslash(found: re.Match[str]) -> str:
    return str(found['symbol'] or found[0])


def read_shown(text: str) -> str:
    return '\n'.join(MARKUP.sub(drop_backslash, block) for block in list_prose(text))


@dataclass(slots=True, kw_only=True, frozen=True)
class MarkupPolicy:
    label: str
    prose: str

    @property
    def shown(self) -> str:
        return read_shown(self.prose)

    def get_tag_problem(self) -> TagInIssueError | None:
        tags = list_tags(self.prose)
        if tags:
            return TagInIssueError(label=self.label, tags=tags)

        return None
