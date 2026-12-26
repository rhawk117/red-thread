"""Pure helpers of the epic checks: where two owned globs meet, cycles, repeats and stack order."""

import re
from collections import Counter
from functools import cache
from graphlib import CycleError, TopologicalSorter
from itertools import product, starmap
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from red_thread_plans.epics.domain import EpicTicket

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


def find_cycle(graph: Mapping[str, Iterable[str]]) -> tuple[str, ...] | None:
    try:
        TopologicalSorter(graph).prepare()
    except CycleError as error:
        return tuple(map(str, reversed(error.args[1])))
    return None


def find_repeats(values: Iterable[str]) -> tuple[str, ...]:
    return tuple(value for value, count in Counter(values).items() if count > 1)


def group_holders(held: Mapping[str, str]) -> dict[str, tuple[str, ...]]:
    return {
        value: tuple(holder for holder, own in held.items() if own == value)
        for value in dict.fromkeys(held.values())
    }


def find_ready(tickets: Sequence[EpicTicket], placed: Sequence[EpicTicket]) -> EpicTicket | None:
    done = {ticket.slug for ticket in placed}
    waiting = (ticket for ticket in tickets if ticket.slug not in done)
    return next((ticket for ticket in waiting if set(ticket.after) <= done), None)


def order_stack(tickets: Sequence[EpicTicket]) -> tuple[EpicTicket, ...]:
    placed: list[EpicTicket] = []
    while (ready := find_ready(tickets, placed)) is not None:
        placed.append(ready)
    return tuple(placed)


def cut_stacks(tickets: Sequence[EpicTicket]) -> dict[str, tuple[EpicTicket, ...]]:
    worktrees = dict.fromkeys(ticket.worktree for ticket in tickets)
    return {
        worktree: order_stack([ticket for ticket in tickets if ticket.worktree == worktree])
        for worktree in worktrees
    }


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
