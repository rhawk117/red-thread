"""Finding ids a script would pass over: cut short, written as a range, or misspelled."""

import re
from typing import TYPE_CHECKING

from red_thread_core.util import squeeze

from red_thread_plans.domain import FINDING_ID, WHOLE_ID
from red_thread_plans.errors import (
    MisspelledFindingIdError,
    ShorthandError,
    UnknownFindingError,
)

if TYPE_CHECKING:
    from red_thread_core.lines import Line

    from red_thread_plans.errors import PlanError

OPENING = r'(?<!\w)(?<!\w\.)'
SHORT_ID = r'(?:[Tt]\d+\.[Ee]|e)\d+(?!\w|[./-](?![CTe]\d)[A-Za-z])'
JOINT = (
    r'(?:[\s,;/&+*`\u2013\u2014\u2026-]|\.{2,}+|\.(?=[Tte]\d)'
    r'|\b(?:and|or|to|through)\b)++'
)
SPAN = r'(?:[\u2013-]|\.{2,}+|\u2026)'
SHORTHAND = re.compile(
    rf'{OPENING}{WHOLE_ID}\b(?:{JOINT}{SHORT_ID})+'
    rf'|{OPENING}{SHORT_ID}{JOINT}{WHOLE_ID}\b'
    rf'|{OPENING}{WHOLE_ID}(?:{SPAN}\d+|\s*(?:{SPAN}|through)\s*{WHOLE_ID})\b'
)
PROMISE_SHORTHAND = re.compile(rf'{SHORTHAND.pattern}|{OPENING}{SHORT_ID}')
SPELLED_ID = re.compile(rf'{OPENING}[Cc]\d+\.(?:[Tt]\d+\.)?[Ee]\d+\b')
LEADING_ZEROS = re.compile(r'(?<=[CTe])0+(?=\d)')


def find_written(pattern: re.Pattern[str], lines: tuple[Line, ...]) -> tuple[Line, ...]:
    text = '\n'.join(line.text for line in lines)
    return tuple(
        lines[text.count('\n', 0, match.start())].replace_with(text=squeeze(match.group()))
        for match in pattern.finditer(text)
    )


def spell_finding_id(written: str) -> str:
    *holders, finding = written.split('.')
    spelled = '.'.join((*map(str.upper, holders), finding.lower()))
    return LEADING_ZEROS.sub('', spelled)


def get_spelling_problem(found: Line) -> MisspelledFindingIdError | UnknownFindingError | None:
    if FINDING_ID.fullmatch(found.text):
        return None

    finding_id = spell_finding_id(found.text)
    if not FINDING_ID.fullmatch(finding_id):
        return UnknownFindingError(line=found.number, finding_id=found.text)

    return MisspelledFindingIdError(line=found.number, written=found.text, finding_id=finding_id)


def list_id_issues(pattern: re.Pattern[str], lines: tuple[Line, ...]) -> tuple[PlanError, ...]:
    shortened = find_written(pattern, lines)
    misspelled = map(get_spelling_problem, find_written(SPELLED_ID, lines))
    return (
        *(ShorthandError(line=found.number, written=found.text) for found in shortened),
        *filter(None, misspelled),
    )


def get_shorthand_issues(lines: tuple[Line, ...]) -> tuple[PlanError, ...]:
    return list_id_issues(SHORTHAND, lines)


def get_promise_id_issues(lines: tuple[Line, ...]) -> tuple[PlanError, ...]:
    return list_id_issues(PROMISE_SHORTHAND, lines)
