"""Pure helpers of the epic checks: who holds a value, and the order of each stack."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from red_thread_plans.epics.domain import EpicTicket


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
