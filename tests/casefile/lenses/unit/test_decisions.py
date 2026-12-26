"""export: every decision is shown, except one that omit names."""

from typing import TYPE_CHECKING

import pytest
from red_thread_casefile.lenses import Selection

from tests.casefile.ledger.builders import create_finding
from tests.casefile.lenses.builders import export
from tests.casefile.lenses.cases import QUEUE_CITE, QUEUE_QUOTE, lens_with_decisions_params
from tests.casefile.lenses.reading import list_all_finding_ids, list_finding_ids, list_headings

if TYPE_CHECKING:
    from red_thread_casefile.lenses import LensName

    from tests.casefile.lenses.builders import PressHarness


def lens_with_decisions_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('lens', lens_with_decisions_params())


class TestDecisions:
    @pytest.fixture
    def stocked(self, press_harness: PressHarness) -> PressHarness:
        press_harness.seed(
            create_finding(finding_number=1, kind='decision', text='keep retries', source='user'),
            create_finding(finding_number=2, kind='decision', text='ship on friday', source='user'),
            create_finding(
                finding_number=3,
                kind='open',
                text='a finding',
                citation=QUEUE_CITE,
                quote=QUEUE_QUOTE,
            ),
        )
        return press_harness

    @lens_with_decisions_cases()
    def test_decisions_appear_even_when_include_names_none_of_them(
        self, stocked: PressHarness, lens: LensName
    ) -> None:
        text = stocked.export_markdown(lens, Selection(include=('e3',)))

        assert sorted(list_finding_ids(text, 'Decided')) == ['e1', 'e2']

    def test_a_decision_the_include_names_is_ordered_by_it(self, stocked: PressHarness) -> None:
        text = stocked.export_markdown('brief', Selection(include=('e2', 'e1')))

        assert list_finding_ids(text, 'Decided') == ['e2', 'e1']

    def test_a_decision_stays_when_the_selection_blocks_other_findings(
        self, stocked: PressHarness
    ) -> None:
        stocked.seed(create_finding(finding_number=4, kind='open', text='a question'))

        text = stocked.export_markdown('brief', Selection(include=(), blocking=('e4',)))

        assert sorted(list_finding_ids(text, 'Decided')) == ['e1', 'e2']

    @lens_with_decisions_cases()
    def test_omit_leaves_out_the_decision_it_names_and_no_other(
        self, stocked: PressHarness, lens: LensName
    ) -> None:
        text = stocked.export_markdown(lens, Selection(omit=('e2',)))

        assert list_finding_ids(text, 'Decided') == ['e1']

    def test_omit_leaves_out_a_decision_the_include_names_too(self, stocked: PressHarness) -> None:
        text = stocked.export_markdown('brief', Selection(include=('e2', 'e1'), omit=('e2',)))

        assert list_all_finding_ids(text) == ['e1']

    def test_the_section_goes_when_omit_names_every_decision(self, stocked: PressHarness) -> None:
        text = stocked.export_markdown('brief', Selection(omit=('e1', 'e2')))

        assert 'Decided' not in list_headings(text)

    def test_the_page_leaves_out_what_the_markdown_leaves_out(self, stocked: PressHarness) -> None:
        export(stocked, 'brief', Selection(omit=('e2',)), html=True)

        page = stocked.read_page('brief')
        assert 'keep retries' in page
        assert 'ship on friday' not in page

    def test_the_result_names_each_decision_left_out_once(self, stocked: PressHarness) -> None:
        assert export(stocked, 'brief', Selection(omit=('e2', 'e1', 'e2'))).omitted == ('e2', 'e1')
        assert export(stocked, 'brief').omitted == ()

    def test_the_issue_shows_no_decision_so_the_result_names_none_as_left_out(
        self, stocked: PressHarness
    ) -> None:
        exported = export(stocked, 'issue', Selection(omit=('e2',)))

        assert exported.omitted == ()
        assert list_all_finding_ids(stocked.read_markdown('issue')) == ['e3']
