"""Stack order and cycles: a stack puts each dependency first, and a reported cycle is real."""

from itertools import chain, pairwise
from typing import TYPE_CHECKING

from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_plans.epics.util import cut_stacks, order_stack
from red_thread_plans.graphs import find_cycle, find_reach, list_waves

from tests.plans.epics.builders import create_fields, place_ticket
from tests.plans.epics.strategies import sound_tickets

if TYPE_CHECKING:
    from red_thread_plans.epics.domain import EpicTicket

NODES = ('t0', 't1', 't2', 't3', 't4')

type Tickets = tuple[EpicTicket, ...]


def create_node(slug: str, after: list[str]) -> EpicTicket:
    return place_ticket(slug, create_fields(after=tuple(after)))


def create_graph(edges: list[list[str]]) -> Tickets:
    return tuple(map(create_node, NODES, edges, strict=True))


def map_dependencies(tickets: Tickets) -> dict[str, tuple[str, ...]]:
    return {ticket.slug: ticket.after for ticket in tickets}


def is_ordered(stack: Tickets) -> bool:
    place = {ticket.slug: number for number, ticket in enumerate(stack)}
    return all(place[need] < place[ticket.slug] for ticket in stack for need in ticket.after)


def release(ticket: EpicTicket) -> EpicTicket:
    return ticket.replace_with(after=())


graphs = st.lists(
    st.lists(st.sampled_from(NODES), max_size=2, unique=True),
    min_size=len(NODES),
    max_size=len(NODES),
).map(create_graph)


@given(tickets=sound_tickets)
def test_a_stack_holds_every_ticket_once_after_its_dependencies(tickets: Tickets) -> None:
    stack = order_stack(tickets[::-1])

    assert sorted(ticket.slug for ticket in stack) == sorted(ticket.slug for ticket in tickets)
    assert is_ordered(stack)


@given(tickets=sound_tickets)
def test_tickets_without_dependencies_keep_the_order_they_were_written_in(
    tickets: Tickets,
) -> None:
    free = tuple(map(release, tickets))

    assert order_stack(free) == free


@given(tickets=sound_tickets)
def test_each_worktree_gets_one_stack_that_holds_its_own_tickets(tickets: Tickets) -> None:
    stacks = cut_stacks(tickets)
    placed = tuple(chain.from_iterable(stacks.values()))

    assert len(placed) == len(tickets)
    assert all(
        ticket.worktree == worktree for worktree, stack in stacks.items() for ticket in stack
    )
    assert all(map(is_ordered, stacks.values()))


@given(tickets=sound_tickets)
def test_a_sound_set_of_tickets_has_no_cycle(tickets: Tickets) -> None:
    assert find_cycle(map_dependencies(tickets)) is None


@given(tickets=graphs)
@example(tickets=create_graph([['t1'], ['t0'], [], [], []]))
@example(tickets=create_graph([['t0'], [], [], [], []]))
def test_a_cycle_is_found_exactly_when_no_stack_holds_every_ticket(tickets: Tickets) -> None:
    cycle = find_cycle(map_dependencies(tickets))

    assert (cycle is None) == (len(order_stack(tickets)) == len(tickets))


@given(tickets=graphs)
@example(tickets=create_graph([['t1'], ['t2'], ['t0'], [], []]))
def test_a_reported_cycle_closes_and_each_ticket_comes_after_the_next(tickets: Tickets) -> None:
    graph = map_dependencies(tickets)
    cycle = find_cycle(graph) or ()

    assert not cycle or cycle[0] == cycle[-1]
    assert all(after in graph[before] for before, after in pairwise(cycle))


@given(tickets=sound_tickets)
def test_each_wave_waits_only_for_the_waves_before_it(tickets: Tickets) -> None:
    graph = map_dependencies(tickets)
    waves = list_waves(graph)
    place = {name: number for number, wave in enumerate(waves) for name in wave}

    assert sorted(chain.from_iterable(waves)) == sorted(graph)
    assert all(place[need] < place[name] for name, needs in graph.items() for need in needs)
    assert all(
        any(place[need] == place[name] - 1 for need in graph[name]) for name in graph if place[name]
    )


@given(tickets=graphs)
@example(tickets=create_graph([['t1'], ['t2'], ['t0'], [], []]))
def test_reach_is_what_is_waited_for_and_all_that_those_wait_for(tickets: Tickets) -> None:
    graph = map_dependencies(tickets)
    reach = {name: find_reach(graph, name) for name in graph}

    assert all(
        reach[name] == frozenset(graph[name]).union(*(reach[need] for need in graph[name]))
        for name in graph
    )
