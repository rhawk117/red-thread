"""What a sound epic comes to, as text: its size and the order of each worktree's stack."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from red_thread_plans.epics.policy import WorktreeStack
    from red_thread_plans.epics.services import SoundEpic


def write_order(stack: WorktreeStack) -> str:
    order = ', then '.join(ticket.slug for ticket in stack.tickets)
    return f'- {stack.tickets[0].worktree}: {order}'


def write_soundness(epic: SoundEpic) -> str:
    stacks = epic.stacks
    counts = f'tickets: {len(epic.document.live)}, worktrees: {len(stacks)}'
    return '\n'.join((counts, *map(write_order, stacks)))
