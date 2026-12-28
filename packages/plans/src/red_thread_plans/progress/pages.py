"""The status of an epic as a document: a table of its tickets, and one of each one's briefs."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from red_thread_core.documents import (
    Document,
    Fact,
    Link,
    Section,
    Table,
    TableRow,
    Text,
    parse_value,
)
from red_thread_core.timekeeping import write_local_minute
from red_thread_core.writers.markdown import MarkdownWriter
from red_thread_core.writers.page import HtmlPage

from red_thread_plans.progress.views import (
    count_tasks,
    describe_task,
    describe_ticket,
    find_tone,
    tally_states,
    write_span,
)

if TYPE_CHECKING:
    from red_thread_core.documents import Line

    from red_thread_plans.progress.domain import EpicProgress, TaskProgress, TicketProgress

RELOAD_SECONDS = 60
TICKET_HEADERS = ('Ticket', 'Status', 'Building', 'In review', 'Briefs')
TASK_HEADERS = ('Brief', 'Status', 'Agent', 'Time')
TICKET_NOTE = (
    'Building runs from the first brief or commit to the pull request, and In review from there'
    ' to the merge.'
)
TASK_NOTE = 'Time is how long the agents of a brief worked on it.'


def write_cell(text: str) -> Line:
    return (Text(value=text),) if text else ()


def name_ticket(ticket: TicketProgress) -> Line:
    if ticket.issue is None:
        return write_cell(ticket.slug)
    return (Link(url=ticket.issue, label=ticket.slug),)


def create_ticket_row(ticket: TicketProgress) -> TableRow:
    cells = (
        name_ticket(ticket),
        describe_ticket(ticket),
        write_cell(write_span(ticket.building)),
        write_cell(write_span(ticket.review)),
        write_cell(count_tasks(ticket.tasks)),
    )
    return TableRow(cells=cells, tone=find_tone(ticket.state))


def create_task_row(task: TaskProgress) -> TableRow:
    cells = (
        write_cell(f'{task.name} {task.title}'.strip()),
        write_cell(describe_task(task.state)),
        write_cell(task.agent),
        write_cell(write_span(task.spent)),
    )
    return TableRow(cells=cells, tone=find_tone(task.state))


def compose_tasks(ticket: TicketProgress) -> Section:
    rows = tuple(map(create_task_row, ticket.tasks))
    return Section(
        title=f'Briefs of {ticket.slug}',
        blocks=(Table(headers=TASK_HEADERS, rows=rows),),
        note=TASK_NOTE,
        folded=ticket.state != 'building',
    )


@dataclass(slots=True, kw_only=True, frozen=True)
class StatusPage:
    progress: EpicProgress

    @property
    def summary(self) -> str:
        read_at = write_local_minute(self.progress.read_at)
        return f'{tally_states(self.progress.tickets)}, read {read_at}'

    def compose_tickets(self) -> Section:
        rows = tuple(map(create_ticket_row, self.progress.tickets))
        table = Table(headers=TICKET_HEADERS, rows=rows)
        return Section(title='Tickets', blocks=(table,), note=TICKET_NOTE)

    def list_facts(self) -> tuple[Fact, ...]:
        progress = self.progress
        issue = () if progress.issue is None else (('Issue', progress.issue),)
        named = (('Epic', progress.id), ('Lands on', progress.base), *issue)
        return tuple(
            Fact(label=label, value=parse_value(value), wide=True) for label, value in named
        )

    def compose(self) -> Document:
        briefed = tuple(ticket for ticket in self.progress.tickets if ticket.tasks)
        building = (ticket for ticket in briefed if ticket.state == 'building')
        others = (ticket for ticket in briefed if ticket.state != 'building')
        return Document(
            title=self.progress.title,
            summary=(write_cell(self.summary),),
            facts=self.list_facts(),
            sections=(self.compose_tickets(), *map(compose_tasks, building)),
            appendix=tuple(map(compose_tasks, others)),
        )


def render_status_page(progress: EpicProgress) -> str:
    document = StatusPage(progress=progress).compose()
    return HtmlPage(document=document, reload_seconds=RELOAD_SECONDS).render()


def write_status(progress: EpicProgress) -> str:
    document = StatusPage(progress=progress).compose()
    return MarkdownWriter(document=document.replace_with(appendix=())).render()
