"""Reads a Markdown line back into the text it was written from."""

import re
from string import punctuation

WRITTEN = re.compile(rf'(?P<code>`[^`]*`)|\\(?P<escaped>[{re.escape(punctuation)}])')


def read_markdown(written: str) -> str:
    return WRITTEN.sub(r'\g<code>\g<escaped>', written)
