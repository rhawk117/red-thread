"""Owned paths as globs: where two of them meet, whether one holds another, and bad spellings."""

import re
from functools import cache
from itertools import chain, product, starmap
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable

type Parts = tuple[str, ...]

DEEP = '**'
STAR = '*'
ANY = '?'
FILLER = 'x'
DOT = '.'
NAMED = 3
ALTERNATIVES = re.compile(r'\{[^{}]*(?:,|\.\.)[^{}]*\}')


def advance(dots: int, char: str) -> int:
    if char != DOT:
        return NAMED
    return min(dots + 1, NAMED)


def pick(left: str, right: str) -> str | None:
    if left == ANY:
        return FILLER if right == ANY else right
    if right in {ANY, left}:
        return left
    return None


def prepend[T: (str, Parts)](head: T, rest: T | None) -> T | None:
    if rest is None:
        return None
    return head + rest


@cache
def meet_names(left: str, right: str, dots: int = 0) -> str | None:
    if not left and not right:
        return '' if dots == NAMED else None

    if left[:1] == STAR:
        return meet_star(left, right, dots)

    if right[:1] == STAR:
        return meet_star(right, left, dots)

    if not left or not right:
        return None

    char = pick(left[0], right[0])
    if char is None:
        return None
    return prepend(char, meet_names(left[1:], right[1:], advance(dots, char)))


def meet_star(starred: str, other: str, dots: int) -> str | None:
    if other[:1] == STAR and dots != NAMED:
        named = prepend(FILLER, meet_names(starred, other, NAMED))
        if named is not None:
            return named

    if (skipped := meet_names(starred[1:], other, dots)) is not None:
        return skipped

    if not other:
        return None

    if other[0] == STAR:
        return meet_names(starred, other[1:], dots)

    char = FILLER if other[0] == ANY else other[0]
    return prepend(char, meet_names(starred, other[1:], advance(dots, char)))


def list_readings(owned: str) -> tuple[Parts, ...]:
    path = PurePosixPath(owned)
    parts, name = path.parts, path.name
    if owned.endswith('/'):
        return ((*parts, STAR, DEEP),)

    if name == DEEP:
        return ((*parts[:-1], STAR, DEEP),)

    is_plain = STAR not in name and ANY not in name
    return (parts, (*parts, STAR, DEEP)) if is_plain else (parts,)


@cache
def meet_paths(left: Parts, right: Parts) -> Parts | None:
    if not left and not right:
        return ()

    if left[:1] == (DEEP,):
        return meet_deep(left, right)

    if right[:1] == (DEEP,):
        return meet_deep(right, left)

    if not left or not right:
        return None

    name = meet_names(left[0], right[0])
    if name is None:
        return None
    return prepend((name,), meet_paths(left[1:], right[1:]))


def meet_deep(deep: Parts, other: Parts) -> Parts | None:
    if (skipped := meet_paths(deep[1:], other)) is not None:
        return skipped

    if not other:
        return None

    if other[0] == DEEP:
        return meet_paths(deep, other[1:])

    name = meet_names(other[0], STAR)
    if name is None:
        return None
    return prepend((name,), meet_paths(deep, other[1:]))


def find_shared_path(left: str, right: str) -> str | None:
    met = starmap(meet_paths, product(list_readings(left), list_readings(right)))
    return next(('/'.join(shared) for shared in met if shared is not None), None)


@cache
def holds_name(outer: str, inner: str) -> bool:
    if outer[:1] == STAR:
        return holds_name(outer[1:], inner) or (bool(inner) and holds_name(outer, inner[1:]))

    if not outer or not inner:
        return outer == inner

    if inner[0] == STAR or outer[0] not in {ANY, inner[0]}:
        return False

    return holds_name(outer[1:], inner[1:])


@cache
def holds_parts(outer: Parts, inner: Parts) -> bool:
    if outer[:2] == (DEEP, STAR):
        return holds_parts((STAR, DEEP, *outer[2:]), inner)

    if outer[:1] == (DEEP,):
        return holds_parts(outer[1:], inner) or (bool(inner) and holds_parts(outer, inner[1:]))

    if inner[:1] == (DEEP,):
        return holds_parts(outer, inner[1:]) and holds_parts(outer, (STAR, *inner))

    if not outer or not inner:
        return outer == inner

    return holds_name(outer[0], inner[0]) and holds_parts(outer[1:], inner[1:])


def holds_path(outer: str, inner: str) -> bool:
    reading, *_ = list_readings(inner)
    return any(holds_parts(held, reading) for held in list_readings(outer))


def list_directories(files: Iterable[str]) -> frozenset[str]:
    above = chain.from_iterable(PurePosixPath(file).parents for file in files)
    return frozenset(map(str, above))


def mark_directory(owned: str, directories: frozenset[str]) -> str:
    return f'{owned}/' if str(PurePosixPath(owned)) in directories else owned


def describe_pattern_fault(owned: str) -> str | None:
    if '[' in owned or ']' in owned:
        return 'uses a [ ] class'

    if ALTERNATIVES.search(owned) is not None:
        return 'names several paths in { }'

    return None


def describe_owned_fault(owned: str) -> str | None:
    path = PurePosixPath(owned)
    if not owned.strip():
        return 'is empty'

    if path.is_absolute():
        return 'is absolute'

    if not path.parts and not owned.endswith('/'):
        return 'names no path under the root'

    if '..' in path.parts:
        return 'climbs out with ..'

    return describe_pattern_fault(owned)
