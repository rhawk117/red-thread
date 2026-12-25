"""SecretPolicy: no text with a secret is sent, and the types in a code sample are no secret."""

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_core.redaction import create_secret_patterns
from red_thread_plans.issues.errors import SecretInIssueError
from red_thread_plans.issues.redaction import SecretPolicy

from tests.plans.issues.builders import write_sample
from tests.plans.issues.strategies import tokens

LABEL = 'the body of ticket cap-attempts'
KEY = '-----BEGIN RSA PRIVATE KEY-----\nMIIBOgIBAAJBAKj34GkxFhD90vcN\n-----END RSA PRIVATE KEY-----'


class TestSecretPolicy:
    patterns = create_secret_patterns()
    lead_ins = st.sampled_from(('', 'Sign in with ', '- key: ', '1. `', '    '))
    fields = st.sampled_from(('password', 'token', 'secret', 'api_key'))
    types = st.sampled_from(('SecretStr', 'str | None', 'string', 'bytes', 'TokenSource'))
    long_types = st.sampled_from(('SecretStr', 'string', 'TokenSource'))
    pass_words = st.from_regex(r'[A-Z][a-z]{2,9}[A-Z][a-z]{2,9}', fullmatch=True)

    def find_problem(self, text: str) -> SecretInIssueError | None:
        return SecretPolicy(label=LABEL, text=text, patterns=self.patterns).get_secret_problem()

    def find_refusal(self, text: str) -> SecretInIssueError:
        problem = self.find_problem(text)
        assert isinstance(problem, SecretInIssueError)
        return problem

    @given(token=tokens, lead_in=lead_ins)
    def test_a_secret_is_refused_and_never_repeated(self, token: str, lead_in: str) -> None:
        refusal = self.find_refusal(f'Count it.\n{lead_in}{token}\nStop it.\n')

        assert LABEL in str(refusal)
        assert token not in str(refusal)

    @given(token=tokens, lead_in=lead_ins)
    def test_a_line_written_as_the_refusal_shows_it_is_taken(
        self, token: str, lead_in: str
    ) -> None:
        refusal = self.find_refusal(f'{lead_in}{token}\n')

        assert self.find_problem('\n'.join(refusal.scrubbed)) is None

    @pytest.mark.regression
    @given(name=fields, held=types)
    @example(name='password', held='SecretStr')
    def test_a_type_in_a_code_sample_is_no_secret(self, name: str, held: str) -> None:
        signature = f'def sign_in({name}: {held}) -> None: ...'

        assert self.find_problem(write_sample(signature)) is None
        assert self.find_problem(f'It adds `{name}: {held}` to the options.\n') is None

    @given(token=tokens, name=fields)
    def test_a_secret_in_a_code_sample_is_refused(self, token: str, name: str) -> None:
        assert self.find_problem(write_sample(f"{name}: str = '{token}'")) is not None
        assert self.find_problem(write_sample(f'{name}: {token}')) is not None

    @given(held=st.lists(tokens, min_size=1, max_size=4))
    def test_the_refusal_lists_every_line_with_a_secret(self, held: list[str]) -> None:
        listed = ''.join(f'{number}. {token}\n' for number, token in enumerate(held, 1))

        numbers = [line.split()[0] for line in self.find_refusal(listed).scrubbed]
        assert numbers == [f'{number}.' for number in range(1, len(held) + 1)]

    @pytest.mark.regression
    @given(name=fields, held=pass_words)
    @example(name='password', held='SunflowerField')
    def test_a_value_shaped_like_a_type_is_refused(self, name: str, held: str) -> None:
        assert self.find_problem(f'Sign in with {name}: {held}\n') is not None
        assert self.find_problem(f'Call `sign_in` with {name}: {held}\n') is not None
        assert self.find_problem(write_sample(f'{name} = {held}')) is not None

    @given(name=fields, held=long_types)
    def test_a_type_with_a_quoted_default_is_refused(self, name: str, held: str) -> None:
        assert self.find_problem(write_sample(f"{name}: {held} = 'hunter2hunter2'")) is not None

    @pytest.mark.regression
    @given(before=lead_ins, after=st.sampled_from(('', '"', '`', ' (revoked)')))
    @example(before='', after='')
    @example(before='key = "', after='"')
    def test_a_key_is_refused_as_one_secret_beside_what_stands_around_it(
        self, before: str, after: str
    ) -> None:
        refusal = self.find_refusal(f'{before}{KEY}{after}\n')

        assert refusal.scrubbed == (f'{before}[REDACTED:private-key]{after}',)
