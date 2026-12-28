"""Bare web addresses in plain text: which GitHub links on its own, and how to end the link."""

import re

INERT = ','
CODE = f'<{INERT}'
SCHEME = r'(?i:https?|ftp)://'
BRACKETED = rf'<{SCHEME}[^\s<>]*>'
BARE = rf'(?:(?<![A-Za-z]){SCHEME}(?=[^\W_])|(?<![^\s*_~(])www\.)[^\s<]*'
ADDRESS = re.compile(BARE)
FITS_BRACKETS = re.compile(rf'{SCHEME}(?:(?!&#?\w+;)[^\s<>])*')
FIRST_WORD = re.compile(r'[A-Za-z]+')
HOST_WITH_UNDERSCORE = re.compile(r'(?:[A-Za-z]+://)?[^/]*_')
SQUARE_PAIR = re.compile(r'\[[^\[\]]*\](?!\()')
MARK = re.compile(r'[^\w\\]|_')
AFTER_LINK = re.compile(r'(?:&[A-Za-z]+;|[?!.,:;*_~\'"])+$')
AFTER_ADDRESS = re.compile(r'(?:&[A-Za-z]+;|[?!.,:;*~\'"])+$')


def is_unpaired(address: str, opening: str, closing: str) -> bool:
    return address.endswith(closing) and address.count(closing) > address.count(opening)


def trim_address(run: str, after: re.Pattern[str]) -> str:
    address = after.sub('', run)
    if is_unpaired(address, '(', ')') or is_unpaired(address, '[', ']'):
        return trim_address(address[:-1], after)

    return address


def is_surely_linked(run: re.Match[str]) -> bool:
    before = run.string[: run.start()]
    return '[' not in SQUARE_PAIR.sub('', before) and not HOST_WITH_UNDERSCORE.match(run[0])


def mask_address(run: re.Match[str]) -> str:
    if not is_surely_linked(run):
        return run[0]

    address = trim_address(run[0], AFTER_LINK)
    return MARK.sub(INERT, address) + run[0].removeprefix(address)


def mask_addresses(text: str) -> str:
    return ADDRESS.sub(mask_address, text)


def end_link(run: re.Match[str]) -> dict[int, str]:
    address = trim_address(run[0], AFTER_ADDRESS)
    if FITS_BRACKETS.fullmatch(address):
        return {run.start(): '<', run.start() + len(address): '>'}

    word = FIRST_WORD.match(address)
    return {} if word is None else {run.start() + word.end(): '\\'}


def must_end(run: re.Match[str], live: frozenset[int]) -> bool:
    is_escaped = not live.isdisjoint(range(run.start(), run.end() + 1))
    return is_escaped or run.string.startswith(CODE, run.end())


def end_links(text: str, live: frozenset[int]) -> dict[int, str]:
    ends = (end_link(run) for run in ADDRESS.finditer(text) if must_end(run, live))
    return {index: mark for end in ends for index, mark in end.items()}
