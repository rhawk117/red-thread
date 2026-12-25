"""Plan text both ways: init's skeleton reads back whole, and a broken frontmatter says why."""

import string
from dataclasses import dataclass

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_plans.domain import Frontmatter, PlanDocument, find_cited_finding_ids
from red_thread_plans.errors import PlanShapeError
from red_thread_plans.packaged import load_outline
from red_thread_plans.schemas import LIGHTS_HINT, read_plan, write_plan

from tests.codec import YAML
from tests.params import as_labelled_params, as_params
from tests.plans.document.builders import (
    CASE_LINE,
    CREATED,
    CRITERION,
    PLAN_ID,
    SOUND_SECTIONS,
    edit_plan,
    find_line_number,
    write_sound_plan,
)
from tests.plans.document.harness import CASE_ID, read_document

LINE_SEPARATOR = chr(0x2028)


@dataclass(slots=True, kw_only=True, frozen=True)
class ShapeFault:
    name: str
    edits: tuple[tuple[str, str], ...]
    hint: str | None = None
    marks: tuple[pytest.MarkDecorator, ...] = ()


def plan_shape_fault_cases() -> pytest.MarkDecorator:
    unopened = ShapeFault(name='no-opening-fence', edits=(('---\n', ''),))
    unclosed = ShapeFault(name='no-closing-fence', edits=(('---\n\n#', '\n#'),))
    stray = ShapeFault(name='unknown-key', edits=(('status:', 'owner: me\nstatus:'),))
    bare = ShapeFault(name='bare-lights', edits=(('lights: null', 'lights: on'),), hint=LIGHTS_HINT)
    blank = ShapeFault(name='blank-branch', edits=(('branch: null', "branch: ' '"),))
    undated = ShapeFault(
        name='impossible-date',
        edits=((f'created: {CREATED}', 'created: 2026-02-30'),),
        marks=(pytest.mark.regression,),
    )
    mistagged = ShapeFault(
        name='value-its-tag-cannot-hold',
        edits=(('head: null', 'head: !!int x'),),
        marks=(pytest.mark.regression,),
    )
    return pytest.mark.parametrize(
        'fault', as_params((unopened, unclosed, stray, bare, blank, undated, mistagged))
    )


def frontmatter_key_cases() -> pytest.MarkDecorator:
    keys = {field.name: field.name for field in Frontmatter.fields()}
    return pytest.mark.parametrize('key', as_labelled_params(keys))


@dataclass(slots=True, kw_only=True, frozen=True)
class BranchChoice:
    name: str
    written: str
    branch: str
    marks: tuple[pytest.MarkDecorator, ...] = ()


def plan_branch_choice_cases() -> pytest.MarkDecorator:
    unset = BranchChoice(name='unset', written='null', branch=PLAN_ID)
    named = BranchChoice(name='named', written='fix/cap-retries', branch='fix/cap-retries')
    return pytest.mark.parametrize('choice', as_params((unset, named)))


def read_sound_plan() -> PlanDocument:
    return read_document(write_sound_plan(CASE_ID))


def find_key_line(text: str, key: str) -> str:
    return next(line for line in text.splitlines() if line.startswith(f'{key}:'))


class TestWritePlan:
    words = st.text(string.ascii_letters + ' ', min_size=1).map(str.strip).filter(bool)
    frontmatters = st.builds(
        Frontmatter,
        id=st.just('20261126-cap-retries'),
        title=st.text(st.characters(codec='utf-8', exclude_characters='\n\r'), min_size=1),
        status=st.sampled_from(('draft', 'accepted', 'done')),
        revision=st.integers(min_value=1, max_value=99),
        created=st.dates(),
        head=st.none() | st.text('0123456789abcdef', min_size=7, max_size=7),
        cases=st.dictionaries(st.sampled_from(('C1', 'C2')), words, max_size=2),
        lights=st.sampled_from((None, 'on', 'off')),
        branch=st.none() | words,
        epic=st.none() | words,
        issue=st.none() | words,
    )

    @pytest.mark.regression
    @given(frontmatter=frontmatters)
    @example(
        frontmatter=Frontmatter(id=PLAN_ID, title=f'a{LINE_SEPARATOR}b', created=CREATED),
    )
    def test_the_frontmatter_init_writes_reads_back_unchanged(
        self, frontmatter: Frontmatter
    ) -> None:
        document = read_plan(YAML, write_plan(YAML, frontmatter, load_outline()))

        assert isinstance(document, PlanDocument), document
        assert document.frontmatter == frontmatter

    @given(frontmatter=frontmatters)
    def test_the_skeleton_holds_every_section_in_order(self, frontmatter: Frontmatter) -> None:
        document = read_plan(YAML, write_plan(YAML, frontmatter, load_outline()))

        assert isinstance(document, PlanDocument), document
        assert tuple(section.title for section in document.sections) == load_outline().sections


class TestReadPlan:
    paragraphs = st.text(st.characters(codec='utf-8', exclude_characters='\n\r`~#'))

    def test_a_criterion_keeps_its_line_number_in_the_file(self) -> None:
        text = write_sound_plan(CASE_ID)

        criteria = read_sound_plan().criteria

        assert [line.number for line in criteria] == [find_line_number(text, CRITERION)]

    @pytest.mark.regression
    @given(paragraph=paragraphs)
    @example(paragraph=f'Stop the job{LINE_SEPARATOR}at the cap.')
    def test_no_character_of_a_paragraph_moves_the_lines_below_it(self, paragraph: str) -> None:
        text = edit_plan(write_sound_plan(CASE_ID), ((SOUND_SECTIONS['Intent'], paragraph),))

        criteria = read_document(text).criteria

        assert [line.number for line in criteria] == [find_line_number(text, CRITERION)]

    def test_a_criterion_yields_the_finding_ids_it_ends_with(self) -> None:
        assert [find_cited_finding_ids(line) for line in read_sound_plan().criteria] == [
            ('C1.e1', 'C1.e2')
        ]

    def test_the_case_aliases_read_back_from_the_frontmatter(self) -> None:
        assert f'{CASE_LINE}{CASE_ID}' in write_sound_plan(CASE_ID)
        assert read_sound_plan().frontmatter.cases == {'C1': CASE_ID}

    @plan_branch_choice_cases()
    def test_the_work_branch_is_the_plan_id_until_one_is_named(self, choice: BranchChoice) -> None:
        text = edit_plan(
            write_sound_plan(CASE_ID), (('branch: null', f'branch: {choice.written}'),)
        )

        document = read_plan(YAML, text)

        assert isinstance(document, PlanDocument), document
        assert document.frontmatter.work_branch == choice.branch

    @plan_shape_fault_cases()
    def test_a_broken_frontmatter_is_refused_with_its_hint(self, fault: ShapeFault) -> None:
        refused = read_plan(YAML, edit_plan(write_sound_plan(CASE_ID), fault.edits))

        assert isinstance(refused, PlanShapeError)
        assert refused.hint == fault.hint

    @pytest.mark.regression
    @frontmatter_key_cases()
    def test_a_yaml_error_names_the_line_of_the_file(self, key: str) -> None:
        sound = write_sound_plan(CASE_ID)
        broken = f'{key}: @'
        text = edit_plan(sound, ((find_key_line(sound, key), broken),))

        refused = read_plan(YAML, text)

        assert isinstance(refused, PlanShapeError)
        assert f'line {find_line_number(text, broken)},' in refused.reason
