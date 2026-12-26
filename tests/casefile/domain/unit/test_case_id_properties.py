"""The id of a case: a day and one to five words in plain letters, and no secret among them."""

import re
from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_casefile.domain import build_case_id
from red_thread_casefile.errors import UnnameableCaseError
from red_thread_casefile.factory import CaseFiles

from tests.core.timekeeping.clock import MOMENT, FixedClock
from tests.core.timekeeping.strategies import moments

if TYPE_CHECKING:
    from datetime import datetime

SHAPE = re.compile(r'\d{8}(?:-[a-z0-9]+){1,5}')
WORDS = re.compile(r'[a-z0-9]+')
PLAIN = 'AbCdEf012'
MARKS = ' -_.,:!'


def write_digits(created: datetime) -> str:
    return f'{created.year:04}{created.month:02}{created.day:02}'


class TestBuildCaseId:
    created = moments
    labels = st.builds(
        '{}{}{}'.format, st.text(max_size=40), st.sampled_from(PLAIN), st.text(max_size=40)
    )
    plain_labels = st.text(alphabet=PLAIN + MARKS, max_size=60).filter(WORDS.search)
    nameless = st.text(
        alphabet=st.sampled_from(MARKS) | st.characters(min_codepoint=0x3041, max_codepoint=0x3096),
        max_size=20,
    )

    @given(created=created, label=labels)
    def test_the_id_is_a_day_then_one_to_five_lowercase_alphanumeric_words(
        self, created: datetime, label: str
    ) -> None:
        assert SHAPE.fullmatch(build_case_id(created, label))

    @given(created=created, label=labels)
    def test_the_id_starts_with_the_day_the_case_was_created(
        self, created: datetime, label: str
    ) -> None:
        assert build_case_id(created, label).startswith(write_digits(created))

    @given(created=created, label=plain_labels)
    @example(created=MOMENT, label='Why the Retry queue stalls on Monday x y')
    def test_the_words_are_the_first_five_of_the_label_lowercased(
        self, created: datetime, label: str
    ) -> None:
        words = WORDS.findall(label.lower())[:5]

        assert build_case_id(created, label) == '-'.join((write_digits(created), *words))

    @pytest.mark.regression
    @given(label=nameless)
    @example(label='')
    @example(label='--  !!  ')
    def test_a_label_with_no_plain_letter_names_no_case(self, label: str) -> None:
        with pytest.raises(UnnameableCaseError, match='--slug'):
            build_case_id(MOMENT, label)


class TestNameCase:
    cases = CaseFiles(clock=FixedClock())
    values = st.from_regex(r'[a-z]{5,9}[0-9][a-z]{6,9}[0-9]{1,3}', fullmatch=True)
    plain_words = st.lists(
        st.sampled_from(('why', 'retry', 'queue', 'stalls')), min_size=1, max_size=5
    )

    @pytest.mark.regression
    @given(value=values)
    @example(value='hunter2hunter2')
    def test_a_secret_in_the_label_does_not_reach_the_id(self, value: str) -> None:
        named = self.cases.name_case(f'DB_PASSWORD={value} leaked')

        assert named == '20261121-db-password-redacted-secret-keyword'

    @given(words=plain_words)
    def test_a_label_without_a_secret_names_the_case_as_it_stands(self, words: list[str]) -> None:
        assert self.cases.name_case(' '.join(words)) == '-'.join(('20261121', *words))
