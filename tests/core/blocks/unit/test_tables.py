"""Table: rows of cells with a tone each, written as an HTML table and as a Markdown one."""

import re
from typing import TYPE_CHECKING

from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_core.documents import Table, TableRow, Text, parse_line
from red_thread_core.packaged import read_asset

from tests.core.writers.reading import read_markdown

if TYPE_CHECKING:
    from red_thread_core.documents import Tone

HEADERS = ('Ticket', 'Status')
CELL = re.compile(r'(?:\\.|[^|\\])+')
WRAPPER = re.compile(r'<div class="([^"]+)">\s*<table>')
PIPE = r'\|'


def create_table(*rows: tuple[str, ...], tone: Tone | None = None) -> Table:
    cells = (tuple(map(parse_line, row)) for row in rows)
    return Table(headers=HEADERS, rows=tuple(TableRow(cells=row, tone=tone) for row in cells))


def render(table: Table) -> str:
    written = table.write_html()
    assert written is not None
    return written.render()


class TestTable:
    texts = st.text(alphabet=st.sampled_from('ab |\\*_[]<>&'), max_size=8)

    def test_a_table_counts_its_rows(self) -> None:
        assert create_table(('a', 'b'), ('c', 'd')).count == 2

    def test_html_names_each_column_and_carries_the_tone_of_a_row(self) -> None:
        page = render(create_table(('cap', 'see `T1`'), tone='good'))

        assert '<th scope="col">Ticket</th>' in page
        assert '<tr data-tone="good">' in page
        assert '<td>see <code>T1</code></td>' in page

    def test_a_row_without_a_tone_carries_none(self) -> None:
        assert 'data-tone' not in render(create_table(('cap', 'waiting')))

    def test_the_stylesheet_styles_the_table_and_the_tone_of_its_rows(self) -> None:
        named = WRAPPER.match(render(create_table(('cap', ''), tone='good')))

        assert named is not None
        styles = read_asset('tailwind.css')
        assert f'.{named[1]} > table {{' in styles
        assert f'.{named[1]} td:first-child::before {{' in styles

    def test_html_shows_the_text_of_a_cell_as_text(self) -> None:
        assert '<td>&lt;b&gt;</td>' in render(create_table(('<b>', '')))

    def test_markdown_has_a_rule_below_the_headers(self) -> None:
        assert create_table(('cap', '')).write_markdown() == (
            '| Ticket | Status |',
            '| --- | --- |',
            '| cap |  |',
        )

    @given(text=texts)
    @example(text='a|b')
    @example(text='\\|')
    def test_no_text_ends_a_markdown_cell_early(self, text: str) -> None:
        row = TableRow(cells=((Text(value=text),), (Text(value='end'),)))

        *_, written = Table(headers=HEADERS, rows=(row,)).write_markdown()

        first, last = CELL.findall(written)
        assert last == ' end '
        assert read_markdown(first) == f' {text} '
