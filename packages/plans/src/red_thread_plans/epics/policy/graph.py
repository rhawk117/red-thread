"""What makes an epic's tickets buildable side by side: their order and the paths they own."""

from dataclasses import dataclass
from itertools import combinations, product
from typing import TYPE_CHECKING

from red_thread_plans.epics.domain import Claim
from red_thread_plans.epics.errors import (
    CrossWorktreeDependencyError,
    DependencyCycleError,
    UnknownDependencyError,
    WorktreeCollisionError,
)
from red_thread_plans.globs import describe_owned_fault, find_shared_path
from red_thread_plans.graphs import find_cycle

if TYPE_CHECKING:
    from red_thread_plans.epics.domain import EpicTicket
    from red_thread_plans.policy import Problems


@dataclass(slots=True, kw_only=True, frozen=True)
class GraphPolicy:
    tickets: tuple[EpicTicket, ...]
    unread: frozenset[str] = frozenset()
    finished: frozenset[str] = frozenset()

    @property
    def by_slug(self) -> dict[str, EpicTicket]:
        return {ticket.slug: ticket for ticket in self.tickets}

    @property
    def worktrees(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(ticket.worktree for ticket in self.tickets))

    def get_dependency_problem(
        self, ticket: EpicTicket
    ) -> UnknownDependencyError | CrossWorktreeDependencyError | None:
        tickets = self.by_slug
        named = [slug for slug in ticket.after if slug not in self.unread]
        unknown = next((slug for slug in named if slug not in tickets), None)
        if unknown is not None:
            return UnknownDependencyError(ticket=ticket, dependency=unknown)

        dependencies = (tickets[slug] for slug in named)
        crossing = next(
            (other for other in dependencies if other.worktree != ticket.worktree), None
        )
        if crossing is None:
            return None
        return CrossWorktreeDependencyError(ticket=ticket, dependency=crossing)

    def get_cycle_problem(self) -> DependencyCycleError | None:
        tickets = self.by_slug
        graph = {
            slug: [other for other in ticket.after if other in tickets]
            for slug, ticket in tickets.items()
        }
        cycle = find_cycle(graph)
        return None if cycle is None else DependencyCycleError(cycle=cycle)

    def list_claims(self, worktree: str) -> tuple[Claim, ...]:
        building = (ticket for ticket in self.tickets if ticket.slug not in self.finished)
        placed = (ticket for ticket in building if ticket.worktree == worktree)
        return tuple(
            Claim(worktree=worktree, ticket=ticket.slug, owned=owned)
            for ticket in placed
            for owned in ticket.owns
            if describe_owned_fault(owned) is None
        )

    def get_collision_problem(self, first: str, second: str) -> WorktreeCollisionError | None:
        pairs = product(self.list_claims(first), self.list_claims(second))
        found = ((left, right, find_shared_path(left.owned, right.owned)) for left, right in pairs)
        return next(
            (
                WorktreeCollisionError(first=left, second=right, example=example)
                for left, right, example in found
                if example is not None
            ),
            None,
        )

    def get_graph_issues(self) -> Problems:
        dependencies = map(self.get_dependency_problem, self.tickets)
        collisions = (
            self.get_collision_problem(first, second)
            for first, second in combinations(self.worktrees, 2)
        )
        return tuple(filter(None, (*dependencies, self.get_cycle_problem(), *collisions)))
