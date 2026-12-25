"""Secrets in a shape the scrubber once let through: half a private key, a default behind a type."""

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_core.redaction import create_secret_patterns

BEGIN = '-----BEGIN RSA PRIVATE KEY-----'
END = '-----END RSA PRIVATE KEY-----'
MARKER = '[REDACTED:private-key]'
ROW = 'MIIEowIBAAKCAQEAx3f9'


class TestHalfAKey:
    patterns = create_secret_patterns()
    rows = st.lists(st.from_regex(r'[A-Za-z0-9+/]{16,64}={0,2}', fullmatch=True), max_size=5)
    margins = st.sampled_from(('', '    ', '> '))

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
    @given(margin=margins, rows=rows)
    @example(margin='', rows=[ROW])
    def test_a_key_with_only_its_first_line_replaced_is_scrubbed_to_its_end(
        self, margin: str, rows: list[str]
    ) -> None:
        scrubbed = self.scrub_lines(margin, MARKER, *rows, END)

        assert scrubbed == f'{margin}{MARKER}\n{margin}{MARKER}'


class TestTypedDefault:
    patterns = create_secret_patterns()
    names = st.sampled_from(('password', 'token', 'client_secret', 'API_KEY'))
    types = st.sampled_from(('str', 'string', 'SecretStr | None', 'dict[str, str]', ''))
    values = st.from_regex(r'[a-z][a-z0-9 ]{4,20}[a-z0-9]', fullmatch=True)

    @pytest.mark.regression
    @given(name=names, held=types, value=values)
    @example(name='password', held='string', value='hunter2hunter2')
    @example(name='password', held='str', value='hunter2hunter2')
    def test_a_quoted_default_behind_a_type_is_scrubbed(
        self, name: str, held: str, value: str
    ) -> None:
        scrubbed = self.patterns.scrub_text(f'{name}: {held} = "{value}"')

        assert scrubbed.endswith('= "[REDACTED:secret-keyword]"')

    @given(value=values)
    def test_the_default_of_another_parameter_is_left_alone(self, value: str) -> None:
        signature = f'def sign_in(token: str, mode: str = "{value}") -> None: ...'

        assert self.patterns.scrub_text(signature) == signature
