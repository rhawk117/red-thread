"""A live finding whose rests_on names a retired finding is flagged wherever it is shown."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_casefile.views import Annotator

from tests.casefile.findings.strategies import POOLED_REFS
from tests.casefile.ledger.builders import create_finding
from tests.casefile.lenses.builders import export
from tests.casefile.lenses.reading import find_item, list_remarks
from tests.casefile.pages.html_reading import list_flags
from tests.params import as_params

if TYPE_CHECKING:
    from tests.casefile.lenses.builders import PressHarness

RETIRED = frozenset({'e1', 'e3', 'T1.e2', 'T2.e11'})
FLAG = 'rests on retired e1'


@dataclass(slots=True, kw_only=True, frozen=True)
class NoteScenario:
    name: str
    rests_on: str | None
    named: tuple[str, ...] = ()
    marks: tuple[pytest.MarkDecorator, ...] = ()


def note_cases() -> pytest.MarkDecorator:
    scenarios = [
        NoteScenario(name='no-note', rests_on=None),
        NoteScenario(name='live-findings', rests_on='e2 and T2.e3'),
        NoteScenario(name='thread-finding', rests_on='T2.e11; no experiment', named=('T2.e11',)),
        NoteScenario(name='in-brackets', rests_on='the log (e2, e3).', named=('e3',)),
        NoteScenario(name='several', rests_on='T2.e3, T2.e11 and e1', named=('T2.e11', 'e1')),
        NoteScenario(name='named-twice', rests_on='e1, and e1 again', named=('e1',)),
        NoteScenario(name='thread-id-is-not-the-short-id', rests_on='T2.e1 and T1.e3'),
        NoteScenario(name='short-id-is-not-the-thread-id', rests_on='e2 and e11'),
        NoteScenario(name='another-case', rests_on='C1.e3'),
        NoteScenario(name='file-name', rests_on='e1.py'),
        NoteScenario(name='machine-type', rests_on='an e1-standard-4 machine'),
        NoteScenario(name='range', rests_on='T2.e3-T2.e11, no test', named=('T2.e11',)),
        NoteScenario(name='short-range', rests_on='T2.e4-e11, no test', named=('T2.e11',)),
        NoteScenario(name='short-range-stays-in-its-thread', rests_on='T2.e2-e3'),
        NoteScenario(name='chain-that-changes-thread', rests_on='e2-T1.e3-e2', named=('T1.e2',)),
        NoteScenario(name='range-in-a-longer-name', rests_on='the e1-e3-large pool'),
    ]
    return pytest.mark.parametrize('scenario', as_params(scenarios))


class TestNamedFindings:
    pooled_lists = st.lists(st.sampled_from(POOLED_REFS), unique=True)
    separators = st.sampled_from((', ', ' and ', ' to '))

    def list_grounds(self, rests_on: str | None, retired: frozenset[str]) -> tuple[str, ...]:
        finding = create_finding(finding_number=9, rests_on=rests_on)
        return Annotator(retired=retired).list_retired_grounds(finding)

    @note_cases()
    def test_only_an_id_the_note_names_counts(self, scenario: NoteScenario) -> None:
        assert self.list_grounds(scenario.rests_on, RETIRED) == scenario.named

    @pytest.mark.regression
    @given(named=pooled_lists, retired=pooled_lists, separator=separators)
    @example(named=['T2.e1', 'e3'], retired=['e3', 'T2.e1'], separator=' to ')
    def test_the_retired_findings_come_in_the_order_the_note_names_them(
        self, named: list[str], retired: list[str], separator: str
    ) -> None:
        grounds = self.list_grounds(separator.join(named), frozenset(retired))

        assert list(grounds) == [finding_id for finding_id in named if finding_id in retired]


class TestShownFlag:
    @pytest.fixture
    def stocked(self, press_harness: PressHarness) -> PressHarness:
        press_harness.seed(
            create_finding(finding_number=1, text='the first reading'),
            create_finding(finding_number=2, text='the second reading', supersedes=('e1', 'e5')),
            create_finding(finding_number=3, text='built on the first', rests_on='e1'),
            create_finding(finding_number=4, text='built on that', rests_on='e3'),
            create_finding(finding_number=5, text='retired as well', rests_on='e1'),
        )
        return press_harness

    def test_the_board_flags_the_finding_that_names_it_and_no_other(
        self, stocked: PressHarness
    ) -> None:
        (flagged,) = [line for line in stocked.case.casefile.show().splitlines() if FLAG in line]

        assert flagged.startswith('- [e3]')

    def test_the_board_page_flags_it_once(self, stocked: PressHarness) -> None:
        stocked.press.draw()

        assert list_flags(stocked.pages.files['board.html']) == [FLAG]

    def test_an_output_flags_it_in_markdown_and_on_its_page(self, stocked: PressHarness) -> None:
        export(stocked, 'brief', html=True)

        text = stocked.read_markdown('brief')
        assert list_remarks(find_item(text, 'e3')) == [FLAG, 'rests on: e1']
        assert list_remarks(find_item(text, 'e4')) == ['rests on: e3']
        assert list_flags(stocked.read_page('brief')) == [FLAG]

    def test_check_does_not_fault_it(self, stocked: PressHarness) -> None:
        assert stocked.case.find_problems() == ()
