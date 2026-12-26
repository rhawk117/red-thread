"""CiteCheck: ok, moved, changed or missing for any quote, line and file, and never an error."""

import string
from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_casefile.policy import CitationReader

if TYPE_CHECKING:
    from collections.abc import Sequence

    from red_thread_casefile.policy import CitationState

NOT_FOUND = 'ABSENT'
MARKER = '[REDACTED:secret-keyword]'


def number_lines(texts: list[str]) -> tuple[str, ...]:
    return tuple(f'#{number:03d} {text}' for number, text in enumerate(texts, 1))


class TestCitationCheck:
    texts = st.text(alphabet=string.ascii_lowercase, min_size=1, max_size=10)
    files = st.builds(number_lines, st.lists(texts, min_size=2, max_size=30))
    out_of_range = st.one_of(st.integers(max_value=0), st.integers(min_value=31))
    file_lines = st.one_of(st.none(), st.lists(st.text(alphabet='ab ', max_size=6), max_size=8))
    quotes = st.text(alphabet='ab', min_size=1, max_size=3)

    def expect(
        self, quote: str, line: int, lines: list[str] | None
    ) -> tuple[CitationState, int | None]:
        if lines is None:
            return ('missing', None)

        held = [n for n, text in enumerate(lines, 1) if quote in ' '.join(text.split())]
        if line in held:
            return ('ok', None)

        if held:
            return ('moved', held[0])

        if 1 <= line <= len(lines):
            return ('changed', None)

        return ('missing', None)

    @given(lines=files, data=st.data())
    def test_a_quote_equal_to_the_cited_line_is_ok_however_the_line_is_padded(
        self, lines: Sequence[str], data: st.DataObject
    ) -> None:
        line = data.draw(st.integers(min_value=1, max_value=len(lines)))
        padded = tuple(f'  {text}\t' for text in lines)

        check = CitationReader(quote=lines[line - 1], line=line, lines=padded)

        assert (check.get_state(), check.moved_to) == ('ok', None)

    @given(lines=files, data=st.data())
    def test_a_quote_on_exactly_one_other_line_is_moved_to_that_line(
        self, lines: tuple[str, ...], data: st.DataObject
    ) -> None:
        line = data.draw(st.integers(min_value=1, max_value=len(lines)))
        found = data.draw(st.integers(min_value=1, max_value=len(lines)).filter(line.__ne__))

        check = CitationReader(quote=lines[found - 1], line=line, lines=lines)

        assert (check.get_state(), check.moved_to) == ('moved', found)

    @given(lines=files, data=st.data())
    def test_a_quote_on_no_line_is_changed_when_the_cited_line_exists(
        self, lines: tuple[str, ...], data: st.DataObject
    ) -> None:
        line = data.draw(st.integers(min_value=1, max_value=len(lines)))

        check = CitationReader(quote=NOT_FOUND, line=line, lines=lines)

        assert (check.get_state(), check.moved_to) == ('changed', None)

    @given(lines=files, line=out_of_range)
    def test_a_quote_on_no_line_is_missing_when_the_cited_line_does_not_exist(
        self, lines: tuple[str, ...], line: int
    ) -> None:
        check = CitationReader(quote=NOT_FOUND, line=line, lines=lines)

        assert (check.get_state(), check.moved_to) == ('missing', None)

    @given(quote=quotes, line=st.integers())
    def test_a_file_that_cannot_be_read_is_missing_whatever_the_quote_and_line(
        self, quote: str, line: int
    ) -> None:
        check = CitationReader(quote=quote, line=line, lines=None)

        assert (check.get_state(), check.moved_to) == ('missing', None)

    @given(quote=quotes, line=st.integers(min_value=-3, max_value=12), lines=file_lines)
    def test_the_state_follows_where_the_quote_sits_for_any_line_number(
        self, quote: str, line: int, lines: list[str] | None
    ) -> None:
        expected = self.expect(quote, line, lines)

        check = CitationReader(
            quote=quote, line=line, lines=None if lines is None else tuple(lines)
        )

        assert (check.get_state(), check.moved_to) == expected


class TestRedactedQuote:
    names = st.from_regex(r'[a-z]{3,8}: ', fullmatch=True)
    values = st.from_regex(r'[A-Za-z0-9][A-Za-z0-9().\[\]_/+-]{5,40}', fullmatch=True)
    endings = st.sampled_from(('', ' -> int:', '"X-Token")', ', "argon2id")', ' || "word"'))
    references = st.sampled_from(('${DB_PASSWORD}', '$DB_PASSWORD', '{{ password }}', '<password>'))
    others = st.lists(st.just('import re'), max_size=5)

    @pytest.mark.regression
    @given(name=names, value=values, ending=endings, above=others)
    @example(name='tokens: ', value='list[str])', ending=' -> int:', above=[])
    @example(name='token = ', value='request.headers.get(', ending='"X-Token")', above=[])
    def test_a_marker_stands_for_the_text_it_was_written_over(
        self, name: str, value: str, ending: str, above: list[str]
    ) -> None:
        written = (*above, f'{name}{value}{ending}', *above)
        line = len(above) + 1
        quote = f'{name}{MARKER}{ending}'

        found = CitationReader(quote=quote, line=line, lines=written, written=written)
        astray = CitationReader(quote=quote, line=line + 1, lines=written, written=written)

        assert (found.get_state(), found.moved_to) == ('ok', None)
        assert (astray.get_state(), astray.moved_to) == ('moved', line)

    @given(name=names, reference=references, ending=endings)
    def test_a_line_whose_secret_was_taken_out_is_changed(
        self, name: str, reference: str, ending: str
    ) -> None:
        written = (f'{name}{reference}{ending}',)

        check = CitationReader(
            quote=f'{name}{MARKER}{ending}', line=1, lines=written, written=written
        )

        assert (check.get_state(), check.moved_to) == ('changed', None)

    @given(name=names, value=values)
    def test_a_quote_that_is_only_a_marker_stands_for_no_line(self, name: str, value: str) -> None:
        written = (f'{name}{value}',)

        check = CitationReader(quote=MARKER, line=1, lines=written, written=written)

        assert check.get_state() == 'changed'
