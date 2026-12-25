"""The pages an epic would send: the body of its issue, and of each ticket that can go now."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from red_thread_plans.epics.writers import EpicWriter
from red_thread_plans.issues.services import IssuePage, TicketWork

if TYPE_CHECKING:
    from red_thread_plans.epics.domain import EpicTicket
    from red_thread_plans.epics.services import EpicPlanner, SoundEpic
    from red_thread_plans.epics.stacks import WorktreeStack
    from red_thread_plans.issues.services import IssueDesk
    from red_thread_plans.policy import Problems

EPIC_BODY = 'epic.md'
TICKET_BODIES = 'tickets'


def name_epic(epic: SoundEpic) -> str:
    return f'epic {epic.document.frontmatter.id}'


def name_ticket(ticket: EpicTicket) -> str:
    return f'ticket {ticket.slug}'


@dataclass(slots=True, kw_only=True, frozen=True)
class EpicPages:
    epic: SoundEpic
    planner: EpicPlanner
    desk: IssueDesk

    def compose_epic(self) -> IssuePage:
        frontmatter = self.epic.document.frontmatter
        scribe = self.desk.create_scribe(self.epic.records, frontmatter.head)
        return IssuePage(
            label=name_epic(self.epic),
            file_name=EPIC_BODY,
            title=frontmatter.title,
            text=EpicWriter(epic=self.epic, scribe=scribe, wording=self.desk.wording).render(),
            record=self.planner.epic.path,
            url=frontmatter.issue,
        )

    def open_work(self, stack: WorktreeStack, ticket: EpicTicket) -> TicketWork | None:
        plan = self.planner.load_plan(ticket)
        if plan is None:
            return None

        return TicketWork(
            label=name_ticket(ticket),
            file_name=f'{TICKET_BODIES}/{ticket.slug}.md',
            plan=plan,
            place=stack.place(ticket),
            parent=stack.epic.issue,
            blocked_by=stack.list_blockers(ticket),
        )

    def compose_tickets(self) -> tuple[IssuePage, ...]:
        opened = (
            self.open_work(stack, ticket)
            for stack, ticket in self.epic.placed
            if not stack.is_done(ticket) and stack.get_waiting_reason(ticket) is None
        )
        return tuple(self.desk.compose_ticket(work) for work in opened if work is not None)

    def get_page_issues(self) -> Problems:
        reasons = (
            self.desk.get_drop_problem(name_ticket(ticket), ticket.dropped)
            for ticket in self.epic.document.dropped
            if ticket.dropped is not None
        )
        pages = map(self.desk.get_page_problem, (self.compose_epic(), *self.compose_tickets()))
        return tuple(filter(None, (*pages, *reasons)))
