"""The last line of a body publish wrote: a digest that shows a later run whether it was edited."""

import re
from hashlib import sha256

from red_thread_core.lines import split_lines

SIGNATURE = re.compile(r'(?P<text>.*)\n<!-- red-thread (?P<digest>[0-9a-f]{12}) -->', re.DOTALL)
DIGEST_SIZE = 12


def settle_text(text: str) -> str:
    return '\n'.join(line.rstrip() for line in split_lines(text)).strip()


def digest_text(text: str) -> str:
    return sha256(settle_text(text).encode()).hexdigest()[:DIGEST_SIZE]


def sign_body(body: str) -> str:
    return f'{body}\n<!-- red-thread {digest_text(body)} -->\n'


def is_as_written(body: str) -> bool:
    signed = SIGNATURE.fullmatch(settle_text(body))
    if signed is None:
        return False
    return digest_text(str(signed['text'])) == str(signed['digest'])
