"""Pure helpers over what waits for what: cycles, repeats, reach and the order of the work."""

from collections import Counter
from graphlib import CycleError, TopologicalSorter
from itertools import chain
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

type Graph = Mapping[str, tuple[str, ...]]


def find_cycle(graph: Mapping[str, Iterable[str]]) -> tuple[str, ...] | None:
    try:
        TopologicalSorter(graph).prepare()
    except CycleError as error:
        return tuple(map(str, reversed(error.args[1])))
    return None


def find_repeats(values: Iterable[str]) -> tuple[str, ...]:
    return tuple(value for value, count in Counter(values).items() if count > 1)


def find_reach(graph: Graph, start: str) -> frozenset[str]:
    reached: frozenset[str] = frozenset()
    fresh = frozenset(graph[start])
    while fresh:
        reached = reached.union(fresh)
        fresh = frozenset(chain.from_iterable(graph[name] for name in fresh)) - reached
    return reached


def list_waves(graph: Graph) -> tuple[tuple[str, ...], ...]:
    sorter = TopologicalSorter(graph)
    sorter.prepare()
    waves: list[tuple[str, ...]] = []
    while ready := frozenset(sorter.get_ready()):
        waves.append(tuple(name for name in graph if name in ready))
        sorter.done(*ready)
    return tuple(waves)
