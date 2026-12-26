"""What to write for a frontmatter value that cannot be read, and the line that holds it."""

import re
from typing import TYPE_CHECKING

from red_thread_core.dto import DTO
from red_thread_core.errors import MalformedDocumentError
from red_thread_core.lines import number_lines

if TYPE_CHECKING:
    from collections.abc import Iterable

    from red_thread_core.codec import Codec
    from red_thread_core.lines import Line

FAULTY_KEY = re.compile(r'`\$\.(?P<known>\w+)|unknown field `(?P<unknown>[^`]+)`')


class FieldHint(DTO, frozen=True, kw_only=True, gc=False):
    key: str
    fix: str


class FieldFault(DTO, frozen=True, kw_only=True, gc=False):
    reason: str
    key: str | None = None


SHARED_HINTS = (
    FieldHint(key='id', fix="Write the name of this file's directory in quotes"),
    FieldHint(key='title', fix='Write the title in quotes'),
    FieldHint(key='status', fix='Write status: draft, status: accepted or status: done'),
    FieldHint(key='revision', fix='Write a whole number, such as revision: 2'),
    FieldHint(key='created', fix='Write the day init ran, such as created: 2026-11-26'),
    FieldHint(key='head', fix='Write the commit in quotes, such as head: "1234567", or null'),
    FieldHint(key='cases', fix='Write each case on its own line below cases: "  C1: <case-id>"'),
    FieldHint(key='issue', fix='Write the URL gh printed when the issue was created, or null'),
)
PLAN_HINTS = (
    *SHARED_HINTS,
    FieldHint(
        key='lights',
        fix=(
            'Quote it: write lights: "on" or lights: "off" with the quotes, because YAML reads a'
            ' bare on or off as true or false'
        ),
    ),
    FieldHint(key='branch', fix='Write the branch in quotes, or null for one named after the id'),
    FieldHint(key='epic', fix='Write the id of the epic in quotes, or null'),
)
EPIC_HINTS = (
    *SHARED_HINTS,
    FieldHint(key='base', fix='Write the branch the work lands on in quotes, such as base: "main"'),
)


def suggest_fix(hints: Iterable[FieldHint], key: str | None) -> str | None:
    return next((hint.fix for hint in hints if hint.key == key), None)


def find_key_line(lines: Iterable[Line], key: str) -> Line | None:
    return next((line for line in lines if line.text.startswith(f'{key}:')), None)


def find_unread_line(codec: Codec, lines: Iterable[Line], reason: str) -> Line | None:
    read = ((line, codec.decode(line.text, object)) for line in lines)
    return next(
        (
            line
            for line, value in read
            if isinstance(value, MalformedDocumentError) and value.reason == reason
        ),
        None,
    )


def explain_fault(codec: Codec, text: str, reason: str) -> FieldFault:
    lines = number_lines(text.split('\n'), 1)
    named = FAULTY_KEY.search(reason)
    key = None if named is None else named['known'] or named['unknown']
    line = find_unread_line(codec, lines, reason) if key is None else find_key_line(lines, key)
    if line is None:
        return FieldFault(reason=reason)

    return FieldFault(reason=f'line {line.number}: {reason}', key=line.text.partition(':')[0])
