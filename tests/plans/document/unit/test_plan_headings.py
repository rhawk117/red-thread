"""Headings and code blocks in a plan: what opens a section, and what stands outside them all."""

import string

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_core.lines import trim
from red_thread_plans.domain import HEADING
from red_thread_plans.errors import (
    PlanShapeError,
    RepeatedSectionError,
    StrayTextError,
    UnknownSectionError,
)
from red_thread_plans.packaged import load_outline
from red_thread_plans.schemas import read_plan

from tests.codec import YAML
from tests.params import as_labelled_params
from tests.plans.document.builders import (
    TITLE,
    fill_section,
    find_line_number,
    write_sound_plan,
)
from tests.plans.document.harness import CASE_ID, create_policy, read_document


def outline_section_cases() -> pytest.MarkDecorator:
    titles = {title.lower(): title for title in load_outline().sections}
    return pytest.mark.parametrize('title', as_labelled_params(titles))


def is_unknown(title: str) -> bool:
    return title not in load_outline().sections


def opens_no_section(paragraph: str) -> bool:
    return bool(paragraph.strip()) and not paragraph.startswith(HEADING)


def write_interface(*lines: str) -> str:
    return fill_section(write_sound_plan(CASE_ID), 'Interface', '\n'.join(lines))


def write_heading_below(title: str) -> str:
    return f'{write_sound_plan(CASE_ID)}{HEADING}{title}\n'


class TestCodeBlocks:
    marks = st.sampled_from(('```', '~~~', '````'))
    infos = st.sampled_from(('sh', 'python'))
    held_lines = st.lists(
        st.builds(
            '{}{}'.format,
            st.sampled_from(('', HEADING, '# ', '- ')),
            st.text(st.characters(codec='utf-8', exclude_characters='\n\r`~')),
        ),
        max_size=5,
    )

    @pytest.mark.regression
    @given(mark=marks, info=infos, held=held_lines)
    @example(mark='```', info='sh', held=['## usage', 'redthread-epic publish'])
    @example(
        mark='~~~',
        info='python',
        held=['def cap(job): ...', '## then', 'def retry(job): ...'],
    )
    def test_a_code_block_stays_whole_in_its_section(
        self, mark: str, info: str, held: list[str]
    ) -> None:
        block = [f'{mark}{info}', *held, mark]

        document = read_document(write_interface(*block))

        interface = document.find_section('Interface')
        assert tuple(section.title for section in document.sections) == load_outline().sections
        assert interface is not None
        assert [line.text for line in trim(interface.lines)] == block

    @pytest.mark.regression
    @given(mark=marks, info=infos, held=held_lines)
    @example(mark='```', info='sh', held=['## usage', 'redthread-epic publish'])
    def test_a_code_block_that_never_closes_is_refused_with_its_line(
        self, mark: str, info: str, held: list[str]
    ) -> None:
        opening = f'{mark}{info}'
        text = write_interface('~~~', 'closed', '~~~', opening, *held)

        refused = read_plan(YAML, text)

        assert isinstance(refused, PlanShapeError)
        assert f'opens on line {find_line_number(text, opening)} ' in refused.reason


class TestHeadingIssues:
    unknown_titles = st.text(string.ascii_letters, min_size=1).filter(is_unknown)

    @pytest.mark.regression
    @given(title=unknown_titles)
    @example(title='then')
    def test_a_heading_the_outline_lacks_is_refused_with_its_line(self, title: str) -> None:
        text = write_heading_below(title)

        (issue,) = create_policy(text).get_plan_issues()

        assert isinstance(issue, UnknownSectionError)
        assert (issue.title, issue.line) == (title, len(text.splitlines()))

    @outline_section_cases()
    def test_a_heading_written_twice_is_refused_with_its_second_line(self, title: str) -> None:
        text = write_heading_below(title)

        (issue,) = create_policy(text).get_plan_issues()

        assert isinstance(issue, RepeatedSectionError)
        assert (issue.title, issue.line) == (title, len(text.splitlines()))


class TestTextAboveTheSections:
    paragraphs = st.text(f'{string.ascii_letters}{string.digits} -*#', min_size=1).filter(
        opens_no_section
    )

    @pytest.mark.regression
    @given(paragraph=paragraphs)
    @example(paragraph='The owner wants no retry of a payment job.')
    @example(paragraph='# A second title')
    def test_text_no_section_holds_is_refused_with_its_line(self, paragraph: str) -> None:
        title = f'# {TITLE}\n'
        text = write_sound_plan(CASE_ID).replace(title, f'{title}\n{paragraph}\n', 1)

        (issue,) = create_policy(text).get_plan_issues()

        assert isinstance(issue, StrayTextError)
        assert issue.line == find_line_number(text, paragraph)

    def test_a_plan_without_its_title_is_still_sound(self) -> None:
        text = write_sound_plan(CASE_ID).replace(f'# {TITLE}\n', '', 1)

        assert create_policy(text).get_plan_issues() == ()
