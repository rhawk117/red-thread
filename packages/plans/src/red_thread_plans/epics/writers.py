"""The body of an epic's issue: its intent, and its tickets by worktree in stack order."""

from dataclasses import dataclass
from itertools import chain
from typing import TYPE_CHECKING

from red_thread_plans.epics.domain import NON_GOALS
from red_thread_plans.issues.schemas import (
    INTENT,
    Block,
    join_blocks,
    join_paragraphs,
    read_section,
    write_code,
)

if TYPE_CHECKING:
    from red_thread_plans.epics.domain import EpicTicket
    from red_thread_plans.epics.services import SoundEpic
    from red_thread_plans.epics.stacks import WorktreeStack
    from red_thread_plans.issues.domain import IssueWording
    from red_thread_plans.issues.schemas import FindingScribe


def write_ticket(number: int, ticket: EpicTicket) -> str:
    return f'{number}. {write_code(ticket.slug)}: {ticket.delivers.text} {ticket.why.text}'


def write_stack(stack: WorktreeStack) -> tuple[str, ...]:
    worktree = stack.tickets[0].worktree
    listed = (write_ticket(number, ticket) for number, ticket in enumerate(stack.tickets, 1))
    return (f'Worktree {write_code(worktree)}, in this order:', '', *listed, '')


@dataclass(slots=True, kw_only=True, frozen=True)
class EpicWriter:
    epic: SoundEpic
    scribe: FindingScribe
    wording: IssueWording

    def write_tickets(self) -> tuple[str, ...]:
        lines = tuple(chain.from_iterable(map(write_stack, self.epic.stacks)))
        return lines[:-1]

    def render(self) -> str:
        document = self.epic.document
        intent = '\n'.join(read_section(document.find_section(INTENT)))
        non_goals = read_section(document.find_section(NON_GOALS))
        blocks = join_blocks((
            Block(title=self.wording.non_goals, lines=non_goals),
            Block(title=self.wording.tickets, lines=self.write_tickets()),
        ))
        cited = self.scribe.write_cited((intent, blocks))
        return join_paragraphs((
            intent,
            self.wording.fill_provenance(document.frontmatter),
            blocks,
            join_blocks((Block(title=self.wording.grounds, lines=cited),)),
        ))
