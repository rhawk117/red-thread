"""An epic's frontmatter that cannot be read is refused with its line and with what to write."""

import pytest
from red_thread_plans.epics.errors import EpicShapeError
from red_thread_plans.epics.schemas import read_epic

from tests.casefile.ledger.builders import CASE_ID
from tests.codec import YAML
from tests.params import as_labelled_params, as_params
from tests.plans.document.builders import edit_plan, find_line_number
from tests.plans.document.faults import FieldFault
from tests.plans.epics.builders import create_epic_frontmatter, write_sound_epic
from tests.plans.epics.memory import create_tickets


def epic_field_fault_cases() -> pytest.MarkDecorator:
    faults = (
        FieldFault(name='number-as-id', line='id: 20261126', fix='in quotes'),
        FieldFault(name='number-as-title', line='title: 7', fix='in quotes'),
        FieldFault(name='capital-status', line='status: Accepted', fix='status: accepted'),
        FieldFault(name='worded-revision', line='revision: two', fix='revision: 2'),
        FieldFault(name='impossible-date', line='created: 2026-02-30', fix='created: 2026-11-26'),
        FieldFault(name='number-as-head', line='head: 1234567', fix='head: "1234567"'),
        FieldFault(name='empty-base', line='base:', fix='base: "main"'),
        FieldFault(name='number-as-issue', line='issue: 7', fix='the URL gh printed'),
    )
    return pytest.mark.parametrize('fault', as_params(faults))


def unknown_key_cases() -> pytest.MarkDecorator:
    lines = {'misspelled': 'bases: main', 'key-of-a-plan': 'lights: on'}
    return pytest.mark.parametrize('line', as_labelled_params(lines))


class TestEpicFrontmatterFaults:
    @pytest.fixture
    def sound(self) -> str:
        return write_sound_epic(create_epic_frontmatter(CASE_ID), create_tickets())

    @pytest.fixture
    def spoiled(self, sound: str, fault: FieldFault) -> str:
        return fault.spoil(sound)

    @pytest.fixture
    def widened(self, sound: str, line: str) -> str:
        return edit_plan(sound, (('base:', f'{line}\nbase:'),))

    @epic_field_fault_cases()
    def test_a_value_its_key_cannot_hold_is_named_with_its_line_and_what_to_write(
        self, spoiled: str, fault: FieldFault
    ) -> None:
        refused = read_epic(YAML, spoiled)

        assert isinstance(refused, EpicShapeError)
        assert refused.reason.startswith(f'line {find_line_number(spoiled, fault.line)}: ')
        assert refused.hint is not None
        assert fault.fix in refused.hint

    @unknown_key_cases()
    def test_a_key_init_did_not_write_is_named_with_its_line_and_the_keys_to_keep(
        self, widened: str, line: str
    ) -> None:
        refused = read_epic(YAML, widened)

        assert isinstance(refused, EpicShapeError)
        assert refused.reason.startswith(f'line {find_line_number(widened, line)}: ')
        assert 'Keep the frontmatter that init wrote: the keys id, title' in str(refused)
