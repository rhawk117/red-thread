"""The lines under Risks: which are read, and which are reported instead of being lost."""

import string
from dataclasses import dataclass

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_plans.domain import RISK_PARTS
from red_thread_plans.errors import (
    MalformedRiskTasksError,
    RepeatedRiskError,
    StrayRiskError,
    UnknownHandlingError,
)

from tests.params import as_labelled_params, as_params
from tests.plans.document.builders import find_line_number
from tests.plans.document.harness import create_policy, read_document
from tests.plans.document.risks import (
    HANDLING,
    HEAD_LINE,
    SIGNAL,
    SOUND_RISK,
    TASKS,
    write_handling,
    write_risky_plan,
    write_tasks,
)

BULLETS = ('*', '+', '1.', '1)')
LOST_RISK = 'R2: The count is lost on a restart. Handling: you intervene.'


@dataclass(slots=True, kw_only=True, frozen=True)
class LooseText:
    name: str
    above: str
    line: str
    marks: tuple[pytest.MarkDecorator, ...] = ()


def loose_text_cases() -> pytest.MarkDecorator:
    tasks_last = f'{HEAD_LINE}\n{SIGNAL}\n{HANDLING}\n{TASKS}'
    texts = (
        LooseText(name='indented-risk', above=f'{SOUND_RISK}\n', line=f'  {LOST_RISK}'),
        LooseText(name='indented-heading', above=f'{SOUND_RISK}\n', line=f'  ### {LOST_RISK}'),
        LooseText(name='below-the-tasks', above=f'{tasks_last}\n', line=f'  {LOST_RISK}'),
        LooseText(name='risk-below-a-part', above=write_handling('accept'), line=LOST_RISK),
        LooseText(
            name='bold-risk-below-a-part',
            above=write_handling('accept'),
            line='**R2: The count is lost on a restart.** Handling: you intervene.',
        ),
        LooseText(
            name='bold-name-below-a-part', above=tasks_last, line='**R2** The count is lost.'
        ),
        LooseText(name='risk-below-none', above='None.', line=LOST_RISK),
        LooseText(name='text-below-none', above='None', line='The count is lost on a restart.'),
        LooseText(name='risk-below-a-reason', above='None: the review found none.', line=LOST_RISK),
    )
    return pytest.mark.parametrize('loose', as_params(texts))


def held_text_cases() -> pytest.MarkDecorator:
    log = '    ~~~\n    # lost\n\n    job 4\n    ~~~'
    return pytest.mark.parametrize(
        'body',
        as_labelled_params({
            'none-over-two-lines': 'None: the review read the queue\nand found no risk in it.',
            'blank-lines-between-the-parts': SOUND_RISK.replace('\n', '\n\n'),
            'code-block-in-a-signal': SOUND_RISK.replace(SIGNAL, f'  - signal: the log\n{log}'),
            'line-that-starts-with-another-risk': write_handling('mitigate, as for\n    R2 and R3'),
        }),
    )


def other_bullet_cases() -> pytest.MarkDecorator:
    names = ('star', 'plus', 'number', 'number-in-brackets')
    return pytest.mark.parametrize(
        'bullet', as_labelled_params(dict(zip(names, BULLETS, strict=True)))
    )


def risk_part_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('part', as_labelled_params({part: part for part in RISK_PARTS}))


def is_not_a_joint(word: str) -> bool:
    return word != 'and'


class TestStrayLines:
    nested_items = st.lists(st.text(string.ascii_letters, min_size=1), min_size=1, max_size=4)

    def assert_only_stray(self, text: str, line: str) -> None:
        (issue,) = create_policy(text).get_risk_issues()
        assert isinstance(issue, StrayRiskError)
        assert issue.line == find_line_number(text, line)

    @pytest.mark.regression
    @given(bullet=st.sampled_from(('-', *BULLETS)), items=nested_items)
    @example(bullet='-', items=['the count resets', 'the job vanishes'])
    def test_a_list_nested_in_a_part_is_reported_once_by_its_first_line(
        self, bullet: str, items: list[str]
    ) -> None:
        nested = [f'    {bullet} {item}' for item in items]
        body = SOUND_RISK.replace(SIGNAL, '\n'.join(('  - signal: one of', *nested)))

        self.assert_only_stray(write_risky_plan(body), nested[0])

    @loose_text_cases()
    def test_text_no_risk_holds_is_reported_and_read_into_none(self, loose: LooseText) -> None:
        text = write_risky_plan(f'{loose.above}\n{loose.line}')

        self.assert_only_stray(text, loose.line)
        assert read_document(text).risks == read_document(write_risky_plan(loose.above)).risks

    @pytest.mark.regression
    @given(
        indent=st.integers(min_value=0, max_value=8),
        words=st.text(string.ascii_letters, min_size=1),
    )
    @example(indent=2, words=LOST_RISK)
    def test_a_paragraph_below_a_risk_is_reported_at_any_indent(
        self, indent: int, words: str
    ) -> None:
        paragraph = f'{" " * indent}{words}'

        self.assert_only_stray(write_risky_plan(f'{SOUND_RISK}\n\n{paragraph}'), paragraph)

    @held_text_cases()
    def test_text_that_wraps_a_risk_or_none_is_not_reported(self, body: str) -> None:
        assert create_policy(write_risky_plan(body)).get_risk_issues() == ()

    @risk_part_cases()
    def test_a_part_written_twice_is_reported_and_the_first_is_kept(self, part: str) -> None:
        second = f'  - {part}: 1, written again'
        text = write_risky_plan(f'{SOUND_RISK}\n{second}')

        self.assert_only_stray(text, second)
        assert read_document(text).risks == read_document(write_risky_plan(SOUND_RISK)).risks

    @other_bullet_cases()
    def test_a_risk_with_another_bullet_is_reported_once(self, bullet: str) -> None:
        head = HEAD_LINE.replace('-', bullet, 1)

        self.assert_only_stray(write_risky_plan(SOUND_RISK.replace(HEAD_LINE, head)), head)

    @other_bullet_cases()
    def test_another_bullet_below_a_sound_risk_is_reported(self, bullet: str) -> None:
        stray = f'{bullet} R2: The count is lost on a restart.'

        self.assert_only_stray(write_risky_plan(f'{SOUND_RISK}\n{stray}'), stray)


class TestRiskNames:
    numbers = st.lists(st.integers(min_value=1, max_value=3), min_size=1, max_size=5)

    @pytest.mark.regression
    @given(numbers=numbers)
    @example(numbers=[1, 1])
    def test_each_risk_named_like_one_above_it_is_reported(self, numbers: list[int]) -> None:
        risks = [SOUND_RISK.replace('R1', f'R{number}') for number in numbers]
        text = write_risky_plan('\n'.join(risks))
        first = find_line_number(text, risks[0].splitlines()[0])
        size = len(SOUND_RISK.splitlines())

        issues = create_policy(text).get_risk_issues()

        assert [
            (issue.risk, issue.line) for issue in issues if isinstance(issue, RepeatedRiskError)
        ] == [
            (f'R{number}', first + index * size)
            for index, number in enumerate(numbers)
            if number in numbers[:index]
        ]
        assert len(issues) == len(numbers) - len(set(numbers))


class TestRiskTasks:
    numbers = st.integers(min_value=1, max_value=99)
    reasons = st.builds(
        '{}, {} {}'.format,
        numbers,
        st.text(string.ascii_lowercase, min_size=1).filter(is_not_a_joint),
        numbers,
    )

    @given(
        numbers=st.lists(numbers, min_size=1, max_size=5),
        joint=st.sampled_from((', ', ',', ' and ', ', and ')),
        ending=st.sampled_from(('', '.')),
    )
    def test_a_list_of_numbers_is_read_whole(
        self, numbers: list[int], joint: str, ending: str
    ) -> None:
        written = joint.join(map(str, numbers))

        (risk,) = read_document(write_risky_plan(write_tasks(f'{written}{ending}'))).risks

        assert risk.has_task_list
        assert risk.tasks == tuple(numbers)

    @pytest.mark.regression
    @given(tasks=reasons)
    @example(tasks='1, because the queue has 5 workers')
    @example(tasks='1, 2 (C1.e4)')
    def test_a_number_in_a_sentence_is_not_a_task(self, tasks: str) -> None:
        (issue,) = create_policy(write_risky_plan(write_tasks(tasks))).get_risk_issues()

        assert isinstance(issue, MalformedRiskTasksError)
        assert issue.tasks == tasks


class TestRiskHandling:
    choices = st.sampled_from(('accept', 'mitigate', 'you intervene'))
    endings = st.text(string.ascii_letters + string.digits, min_size=1)

    @pytest.mark.regression
    @given(choice=choices, ending=endings)
    @example(choice='accept', ending='able? ask')
    def test_a_longer_word_is_not_the_handling_it_starts_with(
        self, choice: str, ending: str
    ) -> None:
        handling = f'{choice}{ending}'

        (issue,) = create_policy(write_risky_plan(write_handling(handling))).get_risk_issues()

        assert isinstance(issue, UnknownHandlingError)
        assert issue.handling == handling
