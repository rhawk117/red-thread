"""Finding ids in the body of a plan: every one is written in full, so that check reads them all."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_core.lines import number_lines
from red_thread_plans.errors import (
    MisspelledFindingIdError,
    ShorthandError,
    UnknownFindingError,
)
from red_thread_plans.finding_ids import get_promise_id_issues, get_shorthand_issues

from tests.params import as_labelled_params, as_params
from tests.plans.document.builders import CRITERION, edit_plan, find_line_number, write_sound_plan
from tests.plans.document.harness import CASE_ID, create_policy

if TYPE_CHECKING:
    from red_thread_plans.errors import PlanError

FINDING_IDS = '(C1.e1, C1.e2)'
FIRST_LINE = 5


@dataclass(slots=True, kw_only=True, frozen=True)
class Shorthand:
    name: str
    text: str
    written: str
    marks: tuple[pytest.MarkDecorator, ...] = ()


def joined_shorthand_cases() -> pytest.MarkDecorator:
    ranges = {
        'range': 'C1.e1-e3',
        'range-of-whole-ids': 'C1.e1-C1.e3',
        'range-to-a-number': 'C1.e1-3',
        'range-with-dots': 'C1.e1..e3',
        'range-of-whole-ids-with-dots': 'C1.e1..C1.e3',
        'range-in-words': 'C1.e1 through C1.e3',
    }
    lists = {
        'second-without-its-case': 'C1.e1, e3',
        'first-without-its-case': 'e3, C1.e1',
        'two-without-their-case': 'C1.e1, e3, e4',
        'thread-without-its-case': 'C1.T1.e1, T2.e3',
        'joined-by-a-word': 'C1.e1 and e3',
        'joined-by-a-dot': 'C1.e1.e3',
        'as-code': 'C1.e1`, `e3',
        'in-bold': 'C1.e1**, **e3',
    }
    whole = tuple(
        Shorthand(name=name, text=f'({written})', written=written)
        for name, written in (ranges | lists).items()
    )
    wrapped = Shorthand(name='over-two-lines', text='(C1.e1,\n  e3)', written='C1.e1, e3')
    return pytest.mark.parametrize('shorthand', as_params((*whole, wrapped)))


def promised_shorthand_cases() -> pytest.MarkDecorator:
    texts = {
        'after-a-kind': '(C1.e1 known, e3 decision)',
        'after-another-word': '(C1.e1, also e3)',
        'after-a-bar': '(C1.e1 | e3)',
        'in-brackets-of-its-own': '(C1.e1) (e3)',
        'after-a-colon': '(C1.e1, C1:e3)',
        'above-the-whole-id': 'The pool runs on e3 (C1.e1).',
    }
    apart = tuple(Shorthand(name=name, text=text, written='e3') for name, text in texts.items())
    thread = Shorthand(
        name='thread-after-a-kind', text='(C1.e1 known, T1.e3 known)', written='T1.e3'
    )
    return pytest.mark.parametrize('shorthand', as_params((*apart, thread)))


def promised_text_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'text',
        as_labelled_params({
            'whole-ids': '(C1.e1, C1.e2 and C2.T1.e3)',
            'ids-over-two-lines': '(C1.e1,\n  C1.e2)',
            'ids-with-their-kinds': '(C1.e1 known, C2.e1 decision)',
            'machine-type': 'On C1.e1, e2-medium is enough.',
            'file-name': 'C1.e1, e2.py',
            'directory': 'C1.e1, e2/pool.py',
            'error-code': 'The linter reports no E501 (C1.e1).',
            'dash-in-a-sentence': 'C1.e1 - 3 workers read it.',
        }),
    )


def missing_number_cases() -> pytest.MarkDecorator:
    ids = {'finding': 'C1.e0', 'finding-with-two-zeros': 'C1.e00', 'thread': 'C1.T0.e1'}
    return pytest.mark.parametrize('written', as_labelled_params(ids))


class TestShorthand:
    whole = st.builds('C{}.e{}'.format, st.integers(1, 9), st.integers(1, 99))

    @joined_shorthand_cases()
    def test_a_shortened_id_is_refused_as_it_is_written(self, shorthand: Shorthand) -> None:
        (issue,) = get_shorthand_issues(number_lines(shorthand.text.split('\n'), FIRST_LINE))

        assert isinstance(issue, ShorthandError)
        assert (issue.line, issue.written) == (FIRST_LINE, shorthand.written)

    @promised_text_cases()
    def test_whole_ids_and_words_like_them_are_not_shorthand(self, text: str) -> None:
        assert get_shorthand_issues(number_lines(text.split('\n'), 1)) == ()

    def test_a_short_word_apart_from_the_ids_is_not_shorthand(self) -> None:
        text = 'The pool runs on e2 (C1.e1).'

        assert get_shorthand_issues(number_lines([text], 1)) == ()

    @given(finding_ids=st.lists(whole), joint=st.sampled_from((', ', ' and ', '; ', '\n')))
    def test_no_list_of_whole_ids_is_shorthand(self, finding_ids: list[str], joint: str) -> None:
        lines = number_lines(joint.join(finding_ids).split('\n'), 1)

        assert get_shorthand_issues(lines) == ()
        assert get_promise_id_issues(lines) == ()


class TestPromisedIds:
    betweens = st.text('abcdefgh ,;|()*:', max_size=12).map('{} '.format)

    @promised_shorthand_cases()
    def test_an_id_apart_from_the_whole_one_is_refused(self, shorthand: Shorthand) -> None:
        (issue,) = get_promise_id_issues(number_lines([shorthand.text], FIRST_LINE))

        assert isinstance(issue, ShorthandError)
        assert (issue.line, issue.written) == (FIRST_LINE, shorthand.written)

    @promised_text_cases()
    def test_whole_ids_and_words_like_them_are_taken(self, text: str) -> None:
        assert get_promise_id_issues(number_lines(text.split('\n'), 1)) == ()

    @pytest.mark.regression
    @given(between=betweens, number=st.integers(min_value=1, max_value=99))
    @example(between=' known, ', number=3)
    def test_an_id_without_its_case_is_refused_whatever_stands_before_it(
        self, between: str, number: int
    ) -> None:
        (issue,) = get_promise_id_issues(number_lines([f'C1.e1{between}e{number}'], 1))

        assert isinstance(issue, ShorthandError)
        assert issue.written.endswith(f'e{number}')


class TestSpelling:
    numbers = st.integers(min_value=1, max_value=99)
    forms = st.sampled_from(('c{}.e{}', 'C{}.E{}', 'c{}.E{}', 'C0{}.e{}', 'C{}.e00{}'))

    def find_issue(self, written: str) -> PlanError:
        (issue,) = get_shorthand_issues(number_lines([f'(C1.e1, {written})'], FIRST_LINE))
        return issue

    @pytest.mark.regression
    @given(form=forms, case=numbers, finding=numbers)
    @example(form='C{}.e00{}', case=1, finding=3)
    @example(form='c{}.e{}', case=1, finding=10)
    def test_an_id_in_another_spelling_is_refused_with_the_right_one(
        self, form: str, case: int, finding: int
    ) -> None:
        issue = self.find_issue(form.format(case, finding))

        assert isinstance(issue, MisspelledFindingIdError)
        assert (issue.line, issue.finding_id) == (FIRST_LINE, f'C{case}.e{finding}')

    def test_a_thread_in_another_spelling_is_refused_with_the_right_one(self) -> None:
        issue = self.find_issue('C1.t02.e3')

        assert isinstance(issue, MisspelledFindingIdError)
        assert issue.finding_id == 'C1.T2.e3'

    @missing_number_cases()
    def test_an_id_with_a_number_no_finding_has_is_unknown(self, written: str) -> None:
        issue = self.find_issue(written)

        assert isinstance(issue, UnknownFindingError)
        assert issue.finding_id == written


class TestShorthandIssues:
    @pytest.mark.regression
    @given(number=st.integers(min_value=1, max_value=99))
    @example(number=3)
    def test_an_id_without_its_case_is_refused_with_its_line(self, number: int) -> None:
        criterion = CRITERION.replace(FINDING_IDS, f'(C1.e1, e{number})')
        text = edit_plan(write_sound_plan(CASE_ID), ((CRITERION, criterion),))

        (issue,) = create_policy(text).get_plan_issues()

        assert isinstance(issue, ShorthandError)
        assert (issue.line, issue.written) == (
            find_line_number(text, criterion),
            f'C1.e1, e{number}',
        )
