"""SecretPolicy on what it once let through: a repeated secret, half a key, a typed default."""

from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_core.redaction import create_secret_patterns
from red_thread_plans.issues.errors import SecretInIssueError
from red_thread_plans.issues.redaction import SecretPolicy

from tests.casefile.redaction.shapes import leak_shape_params, typed_default_params
from tests.params import as_labelled_params
from tests.plans.issues.builders import write_sample
from tests.plans.issues.strategies import tokens

if TYPE_CHECKING:
    from tests.casefile.redaction.shapes import LeakShape

KEY_MARKER = '[REDACTED:private-key]'
KEY_ROW = 'MIIBOgIBAAJBAKj34GkxFhD90vcN'
KEY_END = '-----END RSA PRIVATE KEY-----'
KEY = f'-----BEGIN RSA PRIVATE KEY-----\n{KEY_ROW}\n{KEY_END}'
VALUE = 'hunter2hunter2'


def leak_shape_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('shape', [*typed_default_params(), *leak_shape_params()])


def prose_cases() -> pytest.MarkDecorator:
    lines = {
        'generic-type': 'The signature is def count(tokens: list[str]) -> int',
        'type': 'password: SecretStr',
        'optional-type': 'max_tokens: Optional[int]',
        'call': 'token = request.headers.get("X-Token")',
        'dotted-name': 'PASSWORD_MIN_LENGTH = settings.min_length',
        'python-if': 'if token: mode = "strict"',
        'table-row': '| token: | default = "abcdef" |',
    }
    return pytest.mark.parametrize('line', as_labelled_params(lines))


def code_type_cases() -> pytest.MarkDecorator:
    held = (
        *('list[str]', 'dict[str, int]', 'tuple[str, ...]', 'Sequence[HTTPToken]', 'float64'),
        *('datetime.datetime', 'collections.abc.Mapping[str, bytes]', 'HTTPToken', 'set[int]'),
    )
    return pytest.mark.parametrize('held', [pytest.param(text, id=text) for text in held])


class SecretChecks:
    patterns = create_secret_patterns()

    def find_problem(self, text: str) -> SecretInIssueError | None:
        return SecretPolicy(label='it', text=text, patterns=self.patterns).get_secret_problem()

    def find_refusal(self, text: str) -> SecretInIssueError:
        problem = self.find_problem(text)
        assert isinstance(problem, SecretInIssueError)
        return problem


class TestSecretShapes(SecretChecks):
    fields = st.sampled_from(('password', 'token', 'secret', 'api_key'))
    types = st.sampled_from(('str', 'string', 'SecretStr | None', 'list[str]'))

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


class TestWrittenLines(SecretChecks):
    values = st.from_regex(r'[a-z]{5,9}[0-9][a-z]{6,9}[0-9]{1,3}', fullmatch=True)

    @pytest.mark.regression
    @leak_shape_cases()
    @given(value=values)
    @example(value=VALUE)
    def test_a_value_is_refused_and_never_repeated_however_the_line_writes_it(
        self, shape: LeakShape, value: str
    ) -> None:
        refusal = self.find_refusal(write_sample(shape.write(value)))

        assert value not in str(refusal)
        assert ''.join(refusal.scrubbed) in shape.scrubbed

    @prose_cases()
    def test_a_type_or_a_call_after_a_secret_name_is_no_secret_in_prose(self, line: str) -> None:
        assert self.find_problem(f'{line}\n') is None
