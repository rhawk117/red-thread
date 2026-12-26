"""A text with secrets written over, read as a pattern for the text it was written from."""

import re

from red_thread_core.redaction.syntax import REFERENCE

MARKER = re.compile(r'\[REDACTED:[a-z0-9-]+\]')
WORD = re.compile(r'\w')
HELD = rf'(?!{REFERENCE})[^\s,;"\'`]{{6,400}}?'


def compile_redacted(text: str) -> re.Pattern[str] | None:
    before, *parts = MARKER.split(text)
    if not parts or not any(map(WORD.search, (before, *parts))):
        return None

    held = ''.join(f'(?>{HELD}{re.escape(part)})' for part in parts)
    return re.compile(re.escape(before) + held)
