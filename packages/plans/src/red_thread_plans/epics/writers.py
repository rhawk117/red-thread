"""The body of an epic's issue: its intent, and its tickets by worktree in stack order."""

from dataclasses import dataclass
from itertools import chain
from typing import TYPE_CHECKING

from red_thread_plans.epics.domain import NON_GOALS
from red_thread_plans.fields import ISSUE_URL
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
    from red_thread_plans.epics.policy import WorktreeStack
    from red_thread_plans.epics.services import SoundEpic
    from red_thread_plans.issues.domain import IssueWording
    from red_thread_plans.issues.schemas import FindingScribe


def write_link(issue: str | None, beside: str | None) -> str:
    linked, near = ISSUE_URL.fullmatch(issue or ''), ISSUE_URL.fullmatch(beside or '')
    if linked is None or near is None or linked['home'] != near['home']:
        return ''
    return f' (#{linked["number"]})'


def write_ticket(stack: WorktreeStack, number: int, ticket: EpicTicket) -> str:
    plan = stack.plans.get(ticket.slug)
    link = '' if plan is None else write_link(plan.issue, stack.epic.issue)
    name = f'{write_code(ticket.slug)}{link}'
    return f'{number}. {name}: {ticket.delivers.text} {ticket.why.text}'


def write_stack(stack: WorktreeStack) -> tuple[str, ...]:
    worktree = stack.tickets[0].worktree
    listed = (write_ticket(stack, number, ticket) for number, ticket in enumerate(stack.tickets, 1))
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
