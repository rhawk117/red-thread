"""Lines people write: a secret in one is scrubbed whole, and a line without one stays as it is."""

from time import process_time
from typing import TYPE_CHECKING

import pytest
from detect_secrets.plugins.keyword import DENYLIST
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_core.redaction import create_secret_patterns

from tests.casefile.redaction.shapes import (
    WORD,
    hostile_unit_params,
    leak_shape_params,
    ordinary_line_params,
)

if TYPE_CHECKING:
    from tests.casefile.redaction.shapes import LeakShape


def leak_shape_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('shape', leak_shape_params())


def ordinary_line_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('template', ordinary_line_params())


def hostile_unit_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('unit', hostile_unit_params())


def known_prefix_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        ('prefix', 'length', 'label'),
        [
            pytest.param('AIza', 35, 'google-api-key', id='google'),
            pytest.param('npm_', 36, 'npm-tokens', id='npm'),
            pytest.param('hf_', 34, 'hugging-face-token', id='hugging-face'),
        ],
    )


class TestScrubLines:
    patterns = create_secret_patterns()
    values = st.from_regex(r'[a-z]{5,9}[0-9][a-z]{6,9}[0-9]{1,3}', fullmatch=True)
    words = st.from_regex(r'[a-z]{2,12}', fullmatch=True)
    known_names = st.one_of([st.from_regex(word, fullmatch=True) for word in DENYLIST])
    tails = st.text('abcXYZ0189', min_size=36, max_size=36)
    type_names = st.from_regex(r'([A-Z][a-z]{3,9}){1,3}', fullmatch=True)
    joints = st.sampled_from(('-', ' ', ' use ', " or it's "))
    env_names = st.sampled_from(('DB_PASSWORD', 'API_TOKEN', 'CLIENT_SECRET', 'STRIPE_API_KEY'))
    env_values = st.from_regex(r'[A-Za-z][A-Za-z0-9(){}.!@#^*+_-]{7,24}', fullmatch=True)

    @pytest.mark.regression
    @leak_shape_cases()
    @given(value=values)
    @example(value='hunter2hunter2')
    @example(value='9f8a7b6c5d4e3f2a1b0c')
    def test_the_value_is_replaced_and_nothing_else(self, shape: LeakShape, value: str) -> None:
        assert self.patterns.scrub_text(shape.write(value)) == shape.scrubbed

    @pytest.mark.regression
    @ordinary_line_cases()
    @given(word=words)
    @example(word='production')
    def test_a_line_without_a_secret_is_unchanged(self, template: str, word: str) -> None:
        line = template.replace(WORD, word)

        assert self.patterns.scrub_text(line) == line

    @pytest.mark.regression
    @given(name=type_names)
    @example(name='Tokenizer')
    @example(name='TokenType')
    def test_a_class_name_behind_a_colon_is_a_type_in_code(self, name: str) -> None:
        line = f'def parse(tokenizer: {name}) -> None:'

        assert self.patterns.scrub_text(line, is_code=True) == line

    @given(value=values)
    def test_a_value_behind_a_colon_is_a_secret_in_code_too(self, value: str) -> None:
        assert self.patterns.scrub(f'password: {value}', is_code=True).hits == 1

    @given(name=known_names, value=values)
    def test_every_name_the_library_knows_has_its_value_replaced(
        self, name: str, value: str
    ) -> None:
        scrubbed = self.patterns.scrub_text(f'{name} = "{value}"')

        assert scrubbed == f'{name} = "[REDACTED:secret-keyword]"'

    @known_prefix_cases()
    @given(tail=tails)
    def test_a_bare_token_is_known_by_its_prefix(
        self, prefix: str, length: int, label: str, tail: str
    ) -> None:
        token = f'{prefix}{tail[:length]}'

        assert self.patterns.scrub_text(f'found {token} here') == f'found [REDACTED:{label}] here'

    @pytest.mark.regression
    @given(joint=joints, value=values)
    @example(joint=' ', value='hunter2hunter2')
    @example(joint='-', value='hunter2hunter2')
    def test_a_quoted_value_that_holds_an_apostrophe_is_replaced_whole(
        self, joint: str, value: str
    ) -> None:
        line = f'password: str = "it\'s{joint}{value}"'

        assert self.patterns.scrub_text(line) == 'password: str = "[REDACTED:secret-keyword]"'

    @pytest.mark.regression
    @given(name=env_names, value=env_values)
    @example(name='DB_PASSWORD', value='Xk29(fjeo2lmQ')
    @example(name='DB_PASSWORD', value='correct.horse.battery.staple')
    @example(name='DB_PASSWORD', value='summer.rain42')
    def test_an_environment_line_has_its_value_replaced_even_when_it_reads_as_code(
        self, name: str, value: str
    ) -> None:
        assert self.patterns.scrub_text(f'{name}={value}') == f'{name}=[REDACTED:secret-keyword]'

    @given(value=values)
    def test_a_value_named_once_is_replaced_wherever_it_stands_again(self, value: str) -> None:
        scrubbed = self.patterns.scrub_text(f'password={value}, then log in with {value}.')

        assert value not in scrubbed


class TestHostileText:
    patterns = create_secret_patterns()
    length = 64_000
    seconds = 3.0

    def time_scrub(self, text: str) -> float:
        started = process_time()
        self.patterns.scrub_text(text)
        return process_time() - started

    @hostile_unit_cases()
    def test_a_long_line_is_scrubbed_in_seconds(self, unit: str) -> None:
        text = unit * (self.length // len(unit))

        assert self.time_scrub(text) < self.seconds
