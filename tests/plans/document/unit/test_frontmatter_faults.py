"""A plan's frontmatter that cannot be read is refused with its line and with what to write."""

from dataclasses import dataclass

import pytest
from red_thread_plans.domain import Frontmatter
from red_thread_plans.errors import PlanShapeError
from red_thread_plans.hints import suggest_fix
from red_thread_plans.schemas import read_plan

from tests.codec import YAML
from tests.params import as_labelled_params, as_params
from tests.plans.document.builders import (
    CASE_LINE,
    CREATED,
    edit_plan,
    find_line_number,
    write_sound_plan,
)
from tests.plans.document.harness import CASE_ID


@dataclass(slots=True, kw_only=True, frozen=True)
class ShapeFault:
    name: str
    edits: tuple[tuple[str, str], ...]
    marks: tuple[pytest.MarkDecorator, ...] = ()


@dataclass(slots=True, kw_only=True, frozen=True)
class FieldFault:
    name: str
    line: str
    fix: str
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def key(self) -> str:
        return self.line.partition(':')[0]


def plan_field_fault_cases() -> pytest.MarkDecorator:
    faults = (
        FieldFault(name='number-as-head', line='head: 1234567', fix='head: "1234567"'),
        FieldFault(name='tagged-head', line='head: !!int x', fix='head: "1234567"'),
        FieldFault(name='number-as-id', line='id: 20261126', fix='in quotes'),
        FieldFault(name='number-as-title', line='title: 7', fix='in quotes'),
        FieldFault(name='capital-status', line='status: Accepted', fix='status: accepted'),
        FieldFault(name='worded-revision', line='revision: two', fix='revision: 2'),
        FieldFault(name='impossible-date', line='created: 2026-02-30', fix='created: 2026-11-26'),
        FieldFault(name='date-as-text', line='created: today', fix='created: 2026-11-26'),
        FieldFault(name='bare-lights', line='lights: on', fix='write lights: "on"'),
        FieldFault(name='blank-branch', line="branch: ' '", fix='or null'),
        FieldFault(name='number-as-epic', line='epic: 7', fix='the id of the epic'),
        FieldFault(name='number-as-issue', line='issue: 7', fix='the URL gh printed'),
    )
    return pytest.mark.parametrize('fault', as_params(faults))


def plan_shape_fault_cases() -> pytest.MarkDecorator:
    unopened = ShapeFault(name='no-opening-fence', edits=(('---\n', ''),))
    unclosed = ShapeFault(name='no-closing-fence', edits=(('---\n\n#', '\n#'),))
    unknown = ShapeFault(name='unknown-key', edits=(('status:', 'owner: me\nstatus:'),))
    missing = ShapeFault(name='missing-key', edits=((f'created: {CREATED}\n', ''),))
    return pytest.mark.parametrize('fault', as_params((unopened, unclosed, unknown, missing)))


def frontmatter_key_cases() -> pytest.MarkDecorator:
    keys = {field.name: field.name for field in Frontmatter.fields()}
    return pytest.mark.parametrize('key', as_labelled_params(keys))


def find_key_line(text: str, key: str) -> str:
    return next(line for line in text.splitlines() if line.startswith(f'{key}:'))


class TestFrontmatterFaults:
    @plan_shape_fault_cases()
    def test_a_frontmatter_unlike_the_one_init_wrote_is_refused_with_its_keys(
        self, fault: ShapeFault
    ) -> None:
        refused = read_plan(YAML, edit_plan(write_sound_plan(CASE_ID), fault.edits))

        assert isinstance(refused, PlanShapeError)
        assert 'Keep the frontmatter that init wrote' in str(refused)

    @plan_field_fault_cases()
    def test_a_value_its_key_cannot_hold_is_named_with_its_line_and_what_to_write(
        self, fault: FieldFault
    ) -> None:
        sound = write_sound_plan(CASE_ID)
        text = edit_plan(sound, ((find_key_line(sound, fault.key), fault.line),))

        refused = read_plan(YAML, text)

        assert isinstance(refused, PlanShapeError)
        assert refused.reason.startswith(f'line {find_line_number(text, fault.line)}: ')
        assert refused.hint is not None
        assert fault.fix in refused.hint

    def test_a_case_written_as_a_number_is_named_with_the_line_of_cases(self) -> None:
        text = edit_plan(write_sound_plan(CASE_ID), ((f'{CASE_LINE}{CASE_ID}', f'{CASE_LINE}7'),))

        refused = read_plan(YAML, text)

        assert isinstance(refused, PlanShapeError)
        assert refused.reason.startswith(f'line {find_line_number(text, "cases:")}: ')
        assert refused.hint == suggest_fix('cases')

    def test_a_key_init_did_not_write_is_named_with_its_line(self) -> None:
        text = edit_plan(write_sound_plan(CASE_ID), (('status:', 'owner: me\nstatus:'),))

        refused = read_plan(YAML, text)

        assert isinstance(refused, PlanShapeError)
        assert refused.reason.startswith(f'line {find_line_number(text, "owner: me")}: ')

    @frontmatter_key_cases()
    def test_a_yaml_error_names_the_line_of_the_file(self, key: str) -> None:
        sound = write_sound_plan(CASE_ID)
        broken = f'{key}: @'
        text = edit_plan(sound, ((find_key_line(sound, key), broken),))

        refused = read_plan(YAML, text)

        assert isinstance(refused, PlanShapeError)
        assert f'line {find_line_number(text, broken)},' in refused.reason
