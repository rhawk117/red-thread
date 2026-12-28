"""The status page and its Markdown: the tables, what is folded away and what is escaped."""

from datetime import timedelta
from typing import TYPE_CHECKING

import pytest
from red_thread_core.documents import Table, Text
from red_thread_core.timekeeping import write_local_minute
from red_thread_plans.progress.domain import TaskProgress
from red_thread_plans.progress.pages import (
    RELOAD_SECONDS,
    TASK_HEADERS,
    TICKET_HEADERS,
    StatusPage,
    render_status_page,
    write_status,
)

from tests.casefile.pages.html_reading import find_tags
from tests.plans.epics.builders import BASE, EPIC_ID, TITLE
from tests.plans.issues.builders import name_issue, name_pull
from tests.plans.progress.builders import NOW, create_progress, create_ticket_progress

if TYPE_CHECKING:
    from red_thread_core.documents import Document, Section
    from red_thread_plans.progress.domain import EpicProgress

MARKUP = '<script>alert(1)</script>'


def create_task(title: str = 'Count') -> TaskProgress:
    return TaskProgress(
        name='T1', title=title, state='running', agent='coder', spent=timedelta(minutes=5)
    )


def list_titles(sections: tuple[Section, ...]) -> list[str]:
    return [section.title for section in sections]


def list_tables(document: Document) -> list[Table]:
    blocks = (block for section in document.sections for block in section.blocks)
    return [block for block in blocks if isinstance(block, Table)]


@pytest.fixture
def progress() -> EpicProgress:
    return create_progress(
        create_ticket_progress(
            'count-attempts',
            state='in_review',
            issue=name_issue(2),
            pull=name_pull(12),
            building=timedelta(hours=2, minutes=10),
            review=timedelta(minutes=45),
            tasks=(create_task(),),
        ),
        create_ticket_progress(state='building', issue=name_issue(3), tasks=(create_task(),)),
        create_ticket_progress('write-docs', state='planning'),
    )


class TestStatusPage:
    def test_the_briefs_of_a_ticket_being_built_are_open_and_the_rest_are_folded_away(
        self, progress: EpicProgress
    ) -> None:
        document = StatusPage(progress=progress).compose()

        assert list_titles(document.sections) == ['Tickets', 'Briefs of cap-attempts']
        assert list_titles(document.appendix) == ['Briefs of count-attempts']
        assert [section.folded for section in document.sections] == [False, False]
        assert [section.folded for section in document.appendix] == [True]

    def test_the_summary_says_when_it_was_read(self, progress: EpicProgress) -> None:
        document = StatusPage(progress=progress).compose()

        assert document.summary == (
            (
                Text(
                    value='1 in review, 1 building, 1 being planned, read '
                    f'{write_local_minute(NOW)}'
                ),
            ),
        )

    def test_the_colour_of_a_row_follows_its_state(self) -> None:
        tasks = tuple(create_task().replace_with(state=state) for state in ('failed', 'committed'))
        progress = create_progress(
            create_ticket_progress(state='merged'),
            create_ticket_progress(state='closed'),
            create_ticket_progress(state='building', tasks=tasks),
        )

        tables = list_tables(StatusPage(progress=progress).compose())

        assert [[row.tone for row in table.rows] for table in tables] == [
            ['good', 'flag', 'active'],
            ['flag', 'good'],
        ]

    def test_each_row_has_a_cell_for_every_header(self, progress: EpicProgress) -> None:
        tables = list_tables(StatusPage(progress=progress).compose())

        assert [table.headers for table in tables] == [TICKET_HEADERS, TASK_HEADERS]
        assert all(len(row.cells) == len(table.headers) for table in tables for row in table.rows)

    def test_the_page_reloads_and_links_the_issue_and_the_pull_request(
        self, progress: EpicProgress
    ) -> None:
        page = render_status_page(progress.replace_with(issue=name_issue(1)))

        links = {link['href'] for link in find_tags(page, 'a')}
        assert f'<meta http-equiv="refresh" content="{RELOAD_SECONDS}">' in page
        assert {name_issue(1), name_issue(2), name_issue(3), name_pull(12)} <= links
        assert all(fact in page for fact in (EPIC_ID, BASE, TITLE))

    def test_a_title_with_markup_is_shown_as_text(self) -> None:
        ticket = create_ticket_progress(state='building', tasks=(create_task(MARKUP),))

        page = render_status_page(create_progress(ticket).replace_with(title=MARKUP))

        assert MARKUP not in page
        assert '&lt;script&gt;alert(1)&lt;/script&gt;' in page


class TestStatusText:
    def test_the_text_for_the_chat_has_the_tickets_and_what_is_being_built(
        self, progress: EpicProgress
    ) -> None:
        lines = write_status(progress).splitlines()

        issue, pull = f'[count-attempts]({name_issue(2)})', f'[#12]({name_pull(12)})'
        assert (
            f'| {issue} | in review, {pull} | 2 h 10 min | 45 min | 0 of 1 committed, T1 running |'
            in lines
        )
        assert '| T1 Count | running | coder | 5 min |' in lines
        assert not any('Briefs of count-attempts' in line for line in lines)

    def test_an_epic_without_tickets_is_still_written(self) -> None:
        assert 'no tickets' in write_status(create_progress())
