"""Finding ids in the body of a plan: every one is written in full, so that check reads them all."""

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_core.lines import number_lines
from red_thread_plans.domain import find_shorthand
from red_thread_plans.errors import ShorthandError

from tests.params import as_labelled_params
from tests.plans.document.builders import CRITERION, edit_plan, find_line_number, write_sound_plan
from tests.plans.document.harness import CASE_ID, create_policy

FINDING_IDS = '(C1.e1, C1.e2)'


def shorthand_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        ('text', 'written'),
        [
            pytest.param('(C1.e1, e3)', 'C1.e1, e3', id='second-without-its-case'),
            pytest.param('(e3, C1.e1)', 'e3, C1.e1', id='first-without-its-case'),
            pytest.param('(C1.e1-e3)', 'C1.e1-e3', id='range'),
            pytest.param('(C1.e1-C1.e3)', 'C1.e1-C1.e3', id='range-of-whole-ids'),
            pytest.param('(C1.e1-3)', 'C1.e1-3', id='range-to-a-number'),
            pytest.param('(C1.T1.e1, T2.e3)', 'C1.T1.e1, T2.e3', id='thread-without-its-case'),
            pytest.param('C1.e1 and e3 say', 'C1.e1 and e3', id='joined-by-a-word'),
            pytest.param('`C1.e1`, `e3`', 'C1.e1`, `e3', id='as-code'),
            pytest.param('(C1.e1,\n  e3)', 'C1.e1, e3', id='over-two-lines'),
        ],
    )


def other_text_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'text',
        as_labelled_params({
            'whole-ids': '(C1.e1, C1.e2 and C2.T1.e3)',
            'ids-over-two-lines': '(C1.e1,\n  C1.e2)',
            'machine-type': 'On C1.e1, e2-medium is enough.',
            'file-name': 'C1.e1, e2.py',
            'id-in-brackets-after-a-short-word': 'The pool runs on e2 (C1.e1).',
            'dash-in-a-sentence': 'C1.e1 - 3 workers read it.',
        }),
    )


class TestFindShorthand:
    whole = st.builds('C{}.e{}'.format, st.integers(1, 9), st.integers(1, 99))

    @shorthand_cases()
    def test_a_shortened_id_is_found_as_it_is_written(self, text: str, written: str) -> None:
        (found,) = find_shorthand(number_lines(text.split('\n'), 5))

        assert (found.number, found.text) == (5, written)

    @other_text_cases()
    def test_whole_ids_and_words_like_them_are_not_shorthand(self, text: str) -> None:
        assert find_shorthand(number_lines(text.split('\n'), 1)) == ()

    @given(finding_ids=st.lists(whole), joint=st.sampled_from((', ', ' and ', '; ', '\n')))
    def test_no_list_of_whole_ids_is_shorthand(self, finding_ids: list[str], joint: str) -> None:
        lines = number_lines(joint.join(finding_ids).split('\n'), 1)

        assert find_shorthand(lines) == ()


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
