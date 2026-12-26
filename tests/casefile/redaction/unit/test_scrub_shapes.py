"""Secrets in a shape the scrubber once let through: half a private key, a default behind a type."""

from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_core.redaction import create_secret_patterns

from tests.casefile.redaction.shapes import typed_default_params

if TYPE_CHECKING:
    from tests.casefile.redaction.shapes import LeakShape

BEGIN = '-----BEGIN RSA PRIVATE KEY-----'
END = '-----END RSA PRIVATE KEY-----'
MARKER = '[REDACTED:private-key]'
ROW = 'MIIEowIBAAKCAQEAx3f9'
ENCRYPTED = ('Proc-Type: 4,ENCRYPTED', 'DEK-Info: AES-128-CBC,0A1B2C3D4E5F60718293A4B5C6D7E8F9', '')
VERSIONED = ('Version: GnuPG v2.0.22 (GNU/Linux)', '')


def key_name_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'name',
        [
            pytest.param('RSA PRIVATE KEY', id='rsa'),
            pytest.param('ENCRYPTED PRIVATE KEY', id='encrypted'),
            pytest.param('OPENSSH PRIVATE KEY', id='openssh'),
            pytest.param('PGP PRIVATE KEY BLOCK', id='pgp'),
        ],
    )


def typed_default_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('shape', typed_default_params())


class TestHalfAKey:
    patterns = create_secret_patterns()
    row = st.from_regex(r'[A-Za-z0-9+/]{16,64}={0,2}', fullmatch=True)
    rows = st.lists(row, max_size=5)
    held_rows = st.lists(row, min_size=1, max_size=5)
    cut_rows = st.from_regex(
        r'[A-Za-z0-9+/]{8,40}[ ]?(\.{3}|\N{HORIZONTAL ELLIPSIS})', fullmatch=True
    )
    gaps = st.sampled_from(((), ('',), ('', '')))
    margins = st.sampled_from(('', '    ', '> '))
    headers = st.sampled_from(((), ('',), ENCRYPTED, VERSIONED, ('Comment: work laptop', '')))
    line_ends = st.sampled_from(('\n', '\r\n', r'\n', r'\r\n'))

    def scrub_lines(self, margin: str, *lines: str) -> str:
        return self.patterns.scrub_text('\n'.join(f'{margin}{line}' for line in lines))

    @pytest.mark.regression
    @given(margin=margins, rows=rows)
    @example(margin='', rows=[ROW])
    def test_a_key_that_breaks_off_before_its_end_is_scrubbed_whole(
        self, margin: str, rows: list[str]
    ) -> None:
        assert self.scrub_lines(margin, BEGIN, *rows) == f'{margin}{MARKER}'

    @pytest.mark.regression
    @key_name_cases()
    @given(headers=headers, rows=held_rows, line_end=line_ends)
    @example(headers=('',), rows=[ROW], line_end='\n')
    @example(headers=ENCRYPTED, rows=[ROW], line_end='\n')
    @example(headers=VERSIONED, rows=[ROW], line_end='\r\n')
    @example(headers=(), rows=[ROW], line_end=r'\n')
    def test_a_key_that_breaks_off_below_its_headers_is_scrubbed_whole(
        self, name: str, headers: tuple[str, ...], rows: list[str], line_end: str
    ) -> None:
        half = line_end.join((f'-----BEGIN {name}-----', *headers, *rows))

        assert self.patterns.scrub_text(f'"key": "{half}"') == f'"key": "{MARKER}"'

    @pytest.mark.regression
    @given(rows=rows, cut_row=cut_rows, line_end=line_ends)
    @example(rows=[], cut_row='MIIEvQ/IBADANBgkqh+kiG9w0BAQEFAASCBKcwggSj...', line_end='\n')
    @example(rows=[], cut_row='MIIEvQ/IBADANBgkqh...', line_end=r'\n')
    def test_a_key_whose_last_row_is_cut_with_dots_is_scrubbed_whole(
        self, rows: list[str], cut_row: str, line_end: str
    ) -> None:
        half = line_end.join((BEGIN, *rows, cut_row))

        assert self.patterns.scrub_text(f'"key": "{half}"') == f'"key": "{MARKER}"'
        assert self.patterns.scrub_text(f'The key is {half}') == f'The key is {MARKER}'

    @pytest.mark.regression
    @given(margin=margins, gap=gaps, rows=rows)
    @example(margin='', gap=(), rows=[ROW])
    @example(margin='', gap=('',), rows=[ROW, ROW])
    def test_a_key_with_only_its_first_line_replaced_is_scrubbed_to_its_end(
        self, margin: str, gap: tuple[str, ...], rows: list[str]
    ) -> None:
        scrubbed = self.scrub_lines(margin, MARKER, *gap, *rows, END)

        assert scrubbed == '\n'.join(f'{margin}{line}' for line in (MARKER, *gap, MARKER))

    @pytest.mark.regression
    @given(margin=margins, gap=gaps, rows=held_rows)
    @example(margin='', gap=('',), rows=[ROW, ROW])
    def test_the_rows_below_a_marker_are_scrubbed_when_the_end_is_missing(
        self, margin: str, gap: tuple[str, ...], rows: list[str]
    ) -> None:
        scrubbed = self.scrub_lines(margin, MARKER, *gap, *rows)

        assert scrubbed == '\n'.join(f'{margin}{line}' for line in (MARKER, *gap, MARKER))


class TestTypedDefault:
    patterns = create_secret_patterns()
    names = st.sampled_from(('password', 'token', 'client_secret', 'API_KEY'))
    types = st.sampled_from(('str', 'string', 'SecretStr | None', 'dict[str, str]', ''))
    values = st.from_regex(r'[a-z][a-z0-9 ]{4,20}[a-z0-9]', fullmatch=True)
    held_values = st.from_regex(r'[a-z]{5,9}[0-9][a-z]{6,9}[0-9]{1,3}', fullmatch=True)

    @pytest.mark.regression
    @given(name=names, held=types, value=values)
    @example(name='password', held='string', value='hunter2hunter2')
    @example(name='password', held='str', value='hunter2hunter2')
    def test_a_quoted_default_behind_a_type_is_scrubbed(
        self, name: str, held: str, value: str
    ) -> None:
        scrubbed = self.patterns.scrub_text(f'{name}: {held} = "{value}"')

        assert scrubbed.endswith('= "[REDACTED:secret-keyword]"')

    @pytest.mark.regression
    @typed_default_cases()
    @given(value=held_values)
    @example(value='hunter2hunter2')
    def test_a_default_is_scrubbed_however_the_language_writes_it(
        self, shape: LeakShape, value: str
    ) -> None:
        assert self.patterns.scrub_text(shape.write(value)) == shape.scrubbed

    @given(value=values)
    def test_the_default_of_another_parameter_is_left_alone(self, value: str) -> None:
        signature = f'def sign_in(token: str, mode: str = "{value}") -> None: ...'

        assert self.patterns.scrub_text(signature) == signature
