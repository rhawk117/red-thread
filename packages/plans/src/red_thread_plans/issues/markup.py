"""HTML in a body's prose: a tag outside code, which GitHub drops or acts on and never shows."""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from red_thread_core.lines import find_fenced, number_lines, split_lines
from red_thread_core.util import squeeze
from red_thread_core.writers.escapes import SYMBOL, TAG

from red_thread_plans.issues.errors import TagInIssueError

if TYPE_CHECKING:
    from red_thread_core.lines import Line

NEW_BLOCK = r'\n\s*(?:\n|[-+*>#]|\d+[.)])'
CODE_SPAN = rf'(?P<ticks>`+)(?!`)(?:(?!{NEW_BLOCK}).)+?(?<!`)(?P=ticks)(?!`)'
MARKUP = re.compile(rf'\\{SYMBOL}|{CODE_SPAN}|`+|(?P<tag>{TAG})', re.DOTALL)


def read_unfenced(line: Line, fenced: frozenset[int]) -> str:
    return '' if line.number in fenced else line.text


def list_tags(text: str) -> tuple[str, ...]:
    lines = number_lines(split_lines(text), 1)
    fenced = find_fenced(lines)
    prose = '\n'.join(read_unfenced(line, fenced) for line in lines)
    tags = (found['tag'] for found in MARKUP.finditer(prose))
    return tuple(dict.fromkeys(squeeze(tag) for tag in tags if tag))


@dataclass(slots=True, kw_only=True, frozen=True)
class MarkupPolicy:
    label: str
    prose: str

    def get_tag_problem(self) -> TagInIssueError | None:
        tags = list_tags(self.prose)
        if tags:
            return TagInIssueError(label=self.label, tags=tags)

        return None
