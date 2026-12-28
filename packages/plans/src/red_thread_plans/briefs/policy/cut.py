"""What makes the briefs of a ticket sound together: their order, their files and their reach."""

from dataclasses import dataclass
from itertools import combinations, product, starmap
from typing import TYPE_CHECKING

from red_thread_plans.briefs.errors import (
    BriefCollisionError,
    BriefCycleError,
    UnmetCriterionError,
)
from red_thread_plans.globs import describe_owned_fault, find_shared_path, mark_directory
from red_thread_plans.graphs import find_cycle, find_reach

if TYPE_CHECKING:
    from red_thread_plans.briefs.domain import Brief, BriefSet
    from red_thread_plans.policy import Problems


def list_sound_paths(brief: Brief) -> tuple[str, ...]:
    return tuple(owned for owned in brief.frontmatter.owns if describe_owned_fault(owned) is None)


@dataclass(slots=True, kw_only=True, frozen=True)
class CutPolicy:
    cut: BriefSet
    directories: frozenset[str] = frozenset()
    is_complete: bool = True

    def list_marked_paths(self, brief: Brief) -> tuple[str, ...]:
        return tuple(mark_directory(owned, self.directories) for owned in list_sound_paths(brief))

    def find_shared_file(self, first: Brief, second: Brief) -> str | None:
        pairs = product(self.list_marked_paths(first), self.list_marked_paths(second))
        shared = starmap(find_shared_path, pairs)
        return next(filter(None, shared), None)

    def get_cycle_problem(self) -> BriefCycleError | None:
        cycle = find_cycle(self.cut.graph)
        return None if cycle is None else BriefCycleError(cycle=cycle)

    def get_collision_issues(self) -> tuple[BriefCollisionError, ...]:
        if not self.is_complete:
            return ()

        graph = self.cut.graph
        reach = {name: find_reach(graph, name) for name in graph}
        free = (
            (first, second)
            for first, second in combinations(self.cut.briefs, 2)
            if first.name not in reach[second.name] and second.name not in reach[first.name]
        )
        shared = ((first, second, self.find_shared_file(first, second)) for first, second in free)
        return tuple(
            BriefCollisionError(first=first.name, second=second.name, example=example)
            for first, second, example in shared
            if example is not None
        )

    def get_unmet_issues(self) -> tuple[UnmetCriterionError, ...]:
        if not self.is_complete:
            return ()

        met = {number for brief in self.cut.briefs for number in brief.frontmatter.meets}
        return tuple(
            UnmetCriterionError(number=number, text=text)
            for number, text in enumerate(self.cut.ticket.criteria, 1)
            if number not in met
        )

    def get_cut_issues(self) -> Problems:
        cycle = self.get_cycle_problem()
        ordered = () if cycle is None else (cycle,)
        return (*ordered, *self.get_collision_issues(), *self.get_unmet_issues())
