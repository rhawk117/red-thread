"""GraphPolicy: sound tickets build side by side, and each planted fault is named with its facts."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from red_thread_plans.epics.errors import (
    CrossWorktreeDependencyError,
    DependencyCycleError,
    UnknownDependencyError,
    WorktreeCollisionError,
)
from red_thread_plans.epics.policy import GraphPolicy

from tests.params import as_params
from tests.plans.epics.builders import create_fields, place_ticket
from tests.plans.epics.strategies import WORKTREES, matches_owned, sound_tickets

if TYPE_CHECKING:
    from red_thread_plans.epics.domain import EpicTicket
    from red_thread_plans.errors import PlanError
    from red_thread_plans.policy import Problems

LOOP = ('loop-a', 'loop-b')
INTRUDER = 'intruder'
ROGUE_WORKTREE = 'rogue'

type Tickets = tuple[EpicTicket, ...]


@dataclass(slots=True, kw_only=True, frozen=True)
class GraphFault:
    name: str
    tickets: Tickets
    issue_types: tuple[type[PlanError], ...]
    marks: tuple[pytest.MarkDecorator, ...] = ()


def create_ticket(slug: str, worktree: str, owned: str, after: tuple[str, ...] = ()) -> EpicTicket:
    return place_ticket(slug, create_fields(worktree=worktree, owns=(owned,), after=after))


def graph_fault_cases() -> pytest.MarkDecorator:
    queue = create_ticket('cap-attempts', 'queue', 'src/queue.py')
    faults = (
        GraphFault(
            name='unknown-dependency',
            tickets=(queue, create_ticket('log-attempts', 'queue', 'src/log.py', ('ghost',))),
            issue_types=(UnknownDependencyError,),
        ),
        GraphFault(
            name='dependency-in-another-worktree',
            tickets=(queue, create_ticket('write-docs', 'docs', 'docs/', ('cap-attempts',))),
            issue_types=(CrossWorktreeDependencyError,),
        ),
        GraphFault(
            name='dependency-on-itself',
            tickets=(queue, create_ticket('write-docs', 'docs', 'docs/', ('write-docs',))),
            issue_types=(DependencyCycleError,),
        ),
        GraphFault(
            name='collision-through-globs',
            tickets=(queue, create_ticket('lint-sources', 'lint', '**/*.py')),
            issue_types=(WorktreeCollisionError,),
        ),
        GraphFault(
            name='one-collision-for-each-pair-of-worktrees',
            tickets=(
                queue,
                create_ticket('lint-sources', 'lint', 'src/'),
                create_ticket('type-sources', 'types', 'src/*'),
            ),
            issue_types=(WorktreeCollisionError,) * 3,
        ),
        GraphFault(
            name='one-worktree-owns-a-path-twice',
            tickets=(queue, create_ticket('lint-sources', 'queue', '**/*.py')),
            issue_types=(),
        ),
        GraphFault(
            name='neighbours-that-share-no-path',
            tickets=(queue, create_ticket('type-queue', 'types', 'src/queue.pyi')),
            issue_types=(),
        ),
    )
    return pytest.mark.parametrize('fault', as_params(faults))


def plant_cycle(tickets: Tickets) -> Tickets:
    first, second = LOOP
    return (
        *tickets,
        create_ticket(first, WORKTREES[0], 'core/loop/a', (second,)),
        create_ticket(second, WORKTREES[0], 'core/loop/b', (first,)),
    )


def plant_collision(tickets: Tickets, index: int) -> Tickets:
    return (*tickets, create_ticket(INTRUDER, ROGUE_WORKTREE, tickets[index].owns[-1]))


class TestGraphPolicy:
    picks = st.integers(min_value=0, max_value=20)

    def find_issues(self, tickets: Tickets, finished: frozenset[str] = frozenset()) -> Problems:
        return GraphPolicy(tickets=tickets, finished=finished).get_graph_issues()

    def find_only(self, tickets: Tickets) -> PlanError:
        issues = self.find_issues(tickets)
        assert len(issues) == 1, issues
        return issues[0]

    @graph_fault_cases()
    def test_each_fault_is_named_and_an_overlap_in_one_worktree_is_none(
        self, fault: GraphFault
    ) -> None:
        assert tuple(map(type, self.find_issues(fault.tickets))) == fault.issue_types

    @given(tickets=sound_tickets)
    def test_a_sound_set_of_tickets_has_no_issue(self, tickets: Tickets) -> None:
        assert self.find_issues(tickets) == ()

    @given(tickets=sound_tickets)
    def test_a_planted_cycle_is_named_with_its_tickets_in_order(self, tickets: Tickets) -> None:
        issue = self.find_only(plant_cycle(tickets))

        assert isinstance(issue, DependencyCycleError)
        assert issue.cycle in {(*LOOP, LOOP[0]), (LOOP[1], *LOOP)}

    @given(tickets=sound_tickets, pick=picks)
    def test_two_worktrees_owning_one_path_are_named_with_a_path_both_own(
        self, tickets: Tickets, pick: int
    ) -> None:
        index = pick % len(tickets)

        issue = self.find_only(plant_collision(tickets, index))

        assert isinstance(issue, WorktreeCollisionError)
        assert issue.first.worktree == tickets[index].worktree
        assert (issue.second.worktree, issue.second.ticket) == (ROGUE_WORKTREE, INTRUDER)
        assert matches_owned(issue.example, issue.first.owned)
        assert matches_owned(issue.example, issue.second.owned)

    @given(tickets=sound_tickets, pick=picks)
    def test_a_path_is_free_for_another_worktree_once_its_tickets_are_finished(
        self, tickets: Tickets, pick: int
    ) -> None:
        finished = frozenset(ticket.slug for ticket in tickets)

        planted = plant_collision(tickets, pick % len(tickets))

        assert self.find_issues(planted, finished) == ()
