"""SecretPolicy on what it once let through: a repeated secret, half a key, a typed default."""

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_core.redaction import create_secret_patterns
from red_thread_plans.issues.errors import SecretInIssueError
from red_thread_plans.issues.redaction import SecretPolicy

from tests.plans.issues.strategies import tokens

KEY_MARKER = '[REDACTED:private-key]'
KEY_ROW = 'MIIBOgIBAAJBAKj34GkxFhD90vcN'
KEY_END = '-----END RSA PRIVATE KEY-----'
KEY = f'-----BEGIN RSA PRIVATE KEY-----\n{KEY_ROW}\n{KEY_END}'
VALUE = 'hunter2hunter2'


def write_sample(line: str) -> str:
    return f'Count it.\n\n```python\n{line}\n```\n'


def code_type_cases() -> pytest.MarkDecorator:
    held = (
        *('list[str]', 'dict[str, int]', 'tuple[str, ...]', 'Sequence[HTTPToken]', 'float64'),
        *('datetime.datetime', 'collections.abc.Mapping[str, bytes]', 'HTTPToken', 'set[int]'),
    )
    return pytest.mark.parametrize('held', [pytest.param(text, id=text) for text in held])


class TestSecretShapes:
    patterns = create_secret_patterns()
    fields = st.sampled_from(('password', 'token', 'secret', 'api_key'))
    types = st.sampled_from(('str', 'string', 'SecretStr | None', 'list[str]'))

    def find_problem(self, text: str) -> SecretInIssueError | None:
        return SecretPolicy(label='it', text=text, patterns=self.patterns).get_secret_problem()

    def find_refusal(self, text: str) -> SecretInIssueError:
        problem = self.find_problem(text)
        assert isinstance(problem, SecretInIssueError)
        return problem

    @pytest.mark.regression
    @given(token=tokens)
    @example('AKIAIOSFODNN7EXAMPLE')
    def test_a_secret_is_refused_below_a_line_that_reads_as_its_scrubbed_form(
        self, token: str
    ) -> None:
        (scrubbed,) = self.find_refusal(f'{token}\n').scrubbed

        assert self.find_refusal(f'{scrubbed}\n{token}\n').scrubbed == (scrubbed,)

    def test_a_key_is_said_to_go_from_its_begin_line_to_its_end_line(self) -> None:
        refusal = self.find_refusal(f'{KEY}\n')

        assert f'One {KEY_MARKER} stands for the whole key' in str(refusal)
        assert KEY_ROW not in str(refusal)

    def test_a_key_with_only_its_begin_line_replaced_is_refused(self) -> None:
        refusal = self.find_refusal(f'{KEY_MARKER}\n{KEY_ROW}\n{KEY_END}\n')

        assert KEY_ROW not in str(refusal)
        assert refusal.scrubbed == (KEY_MARKER,)

    def test_a_key_that_lost_both_its_lines_is_refused(self) -> None:
        refusal = self.find_refusal(f'{KEY_MARKER}\n{KEY_ROW}\nq83vEjRWeJA=\n')

        assert KEY_ROW not in str(refusal)
        assert 'q83vEjRWeJA=' not in str(refusal)

    def test_a_marker_above_plain_words_is_no_secret(self) -> None:
        assert self.find_problem(f'{KEY_MARKER}\nDone\n') is None

    @pytest.mark.regression
    @given(name=fields, held=types)
    @example(name='password', held='string')
    @example(name='password', held='str')
    def test_a_default_behind_a_type_is_refused_and_never_repeated(
        self, name: str, held: str
    ) -> None:
        refusal = self.find_refusal(write_sample(f'{name}: {held} = "{VALUE}"'))

        assert VALUE not in str(refusal)
        assert refusal.scrubbed == (f'{name}: {held} = "[REDACTED:secret-keyword]"',)

    @code_type_cases()
    def test_a_type_that_holds_other_types_is_no_secret(self, held: str) -> None:
        assert self.find_problem(write_sample(f'def count(tokens: {held}) -> None: ...')) is None
        assert self.find_problem(f'It adds `tokens: {held}` to the options.\n') is None
