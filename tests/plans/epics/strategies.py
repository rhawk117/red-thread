"""Owned globs, the paths they match and whole sound sets of tickets, for the epic properties."""

from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Literal

from hypothesis import strategies as st

from tests.casefile.findings.strategies import words
from tests.plans.epics.builders import create_fields, place_ticket

if TYPE_CHECKING:
    from collections.abc import Mapping

    from red_thread_plans.epics.domain import EpicTicket, TicketFields

type GlobMode = Literal['keep', 'star', 'any', 'tail', 'deep', 'skip', 'dir']

GLOB_MODES: tuple[GlobMode, ...] = ('keep', 'star', 'any', 'tail', 'deep', 'skip', 'dir')
WORKTREES = ('core', 'docs', 'web')
RESTING = ('C1.e1', 'C1.e2')
DOT_NAMES = frozenset({'.', '..'})
WILDCARDS = frozenset('*?')
MAX_PARTS = 4


def is_name(segment: str) -> bool:
    return segment not in DOT_NAMES


def join_parts(parts: list[str]) -> str:
    return '/'.join(parts)


def join_owned(parts: list[str], as_directory: bool) -> str:
    joined = '/'.join(parts)
    return f'{joined}/' if as_directory else joined


def matches_owned(path: str, owned: str) -> bool:
    place = PurePosixPath(path)
    if owned.endswith('/'):
        return place.full_match(f'{owned}**')

    is_plain = WILDCARDS.isdisjoint(PurePosixPath(owned).name)
    return place.full_match(owned) or (is_plain and place.full_match(f'{owned}/**'))


def glob_segment(segment: str, mode: GlobMode) -> tuple[str, ...]:
    shapes: dict[GlobMode, tuple[str, ...]] = {
        'keep': (segment,),
        'star': ('*',),
        'any': (f'?{segment[1:]}',),
        'tail': (f'{segment[0]}*',),
        'deep': ('**',),
        'skip': ('**', segment),
        'dir': (segment,),
    }
    return shapes[mode]


def glob_path(path: str, modes: list[GlobMode]) -> str:
    parts = path.split('/')
    globbed = [
        shape
        for part, mode in zip(parts, modes, strict=False)
        for shape in glob_segment(part, mode)
    ]
    if modes[len(parts) - 1] == 'dir' and len(parts) > 1:
        return join_owned(globbed[:-1], as_directory=True)
    return join_parts(globbed)


names = st.text(alphabet='ab.', min_size=1, max_size=3).filter(is_name)
paths = st.lists(names, min_size=1, max_size=MAX_PARTS).map(join_parts)
segment_globs = st.text(alphabet='ab.*?', min_size=1, max_size=3).filter(is_name)
owned_globs = st.builds(
    join_owned,
    st.lists(st.one_of(segment_globs, st.just('**')), min_size=1, max_size=MAX_PARTS),
    st.booleans(),
)
glob_modes = st.lists(st.sampled_from(GLOB_MODES), min_size=MAX_PARTS, max_size=MAX_PARTS)
worktree_tails = st.lists(
    st.sampled_from(('**', '*', '*.py', 'a?', 'src', 'x.md', 'docs/')), min_size=1, max_size=3
).map(join_parts)


@dataclass(slots=True, kw_only=True, frozen=True)
class TicketSeed:
    worktree: str
    delivers: str
    why: str
    resting: str
    picks: tuple[int, ...]
    tails: tuple[str, ...]


def name_ticket(index: int) -> str:
    return f't{index}'


def pick_dependencies(seeds: list[TicketSeed], index: int) -> tuple[str, ...]:
    worktree = seeds[index].worktree
    earlier = [name_ticket(number) for number in range(index) if seeds[number].worktree == worktree]
    if not earlier:
        return ()
    return tuple(dict.fromkeys(earlier[pick % len(earlier)] for pick in seeds[index].picks))


def create_seeded_fields(seeds: list[TicketSeed], index: int) -> TicketFields:
    seed = seeds[index]
    return create_fields(
        delivers=seed.delivers,
        why=f'{seed.why} ({seed.resting})',
        worktree=seed.worktree,
        owns=tuple(f'{seed.worktree}/{tail}' for tail in seed.tails),
        after=pick_dependencies(seeds, index),
    )


def assemble_fields(seeds: list[TicketSeed]) -> dict[str, TicketFields]:
    return {name_ticket(index): create_seeded_fields(seeds, index) for index in range(len(seeds))}


def place_tickets(fields: Mapping[str, TicketFields]) -> tuple[EpicTicket, ...]:
    return tuple(
        place_ticket(slug, held, line) for line, (slug, held) in enumerate(fields.items(), 1)
    )


phrases = st.text(st.characters(categories=('L', 'P', 'S')), min_size=1, max_size=20)
ticket_seeds = st.builds(
    TicketSeed,
    worktree=st.sampled_from(WORKTREES),
    delivers=words,
    why=phrases,
    resting=st.sampled_from(RESTING),
    picks=st.lists(st.integers(min_value=0, max_value=9), max_size=3).map(tuple),
    tails=st.lists(worktree_tails, min_size=1, max_size=3).map(tuple),
)
sound_fields = st.lists(ticket_seeds, min_size=1, max_size=8).map(assemble_fields)
sound_tickets = sound_fields.map(place_tickets)
