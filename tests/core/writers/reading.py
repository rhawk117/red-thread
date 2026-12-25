"""Reads a Markdown line back into the text it was written from."""

import re
from string import punctuation

CODE = r'(?P<code>`[^`]+`)'
ADDRESS = r'<(?P<address>https?://[^\s<>]*)>'
BRACKETED = re.compile(rf'{CODE}|{ADDRESS}')
WRITTEN = re.compile(rf'{CODE}|{ADDRESS}|\\(?P<escaped>[{re.escape(punctuation)}])')


def drop_brackets(text: str) -> str:
    return BRACKETED.sub(r'\g<code>\g<address>', text)


def read_markdown(written: str) -> str:
    return WRITTEN.sub(r'\g<code>\g<address>\g<escaped>', written)
