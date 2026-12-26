"""export: a selection that names no live finding raises and writes nothing."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from red_thread_casefile.errors import (
    UnknownSelectedFindingError,
    UnomittableFindingError,
    UnshownSelectedFindingError,
)
from red_thread_casefile.lenses import Selection

from tests.casefile.ledger.builders import create_finding
from tests.casefile.lenses.builders import create_numbered_findings, export
from tests.params import as_params

if TYPE_CHECKING:
    from red_thread_casefile.domain import FindingKind
    from red_thread_casefile.lenses import LensName

    from tests.casefile.lenses.builders import PressHarness

PREVIOUS = 'a brief written by an earlier export\n'


@dataclass(slots=True, kw_only=True, frozen=True)
class UnknownFindingScenario:
    name: str
    selection: Selection
    unknown: str
    marks: tuple[pytest.MarkDecorator, ...] = ()


def selection_finding_id_cases() -> pytest.MarkDecorator:
    scenarios = [
        UnknownFindingScenario(
            name='include-never-existed', selection=Selection(include=('e99',)), unknown='e99'
        ),
        UnknownFindingScenario(
            name='blocking-never-existed', selection=Selection(blocking=('e99',)), unknown='e99'
        ),
        UnknownFindingScenario(
            name='include-names-a-retired-finding',
            selection=Selection(include=('e1',)),
            unknown='e1',
        ),
        UnknownFindingScenario(
            name='blocking-names-a-retired-finding',
            selection=Selection(blocking=('e1',)),
            unknown='e1',
        ),
        UnknownFindingScenario(
            name='thread-finding-id-in-no-thread',
            selection=Selection(include=('T1.e1',)),
            unknown='T1.e1',
        ),
        UnknownFindingScenario(
            name='live-finding-ids-then-one-unknown',
            selection=Selection(include=('e2', 'e3', 'e99')),
            unknown='e99',
        ),
        UnknownFindingScenario(
            name='unknown-blocking-beside-valid-include',
            selection=Selection(include=('e2',), blocking=('e77',)),
            unknown='e77',
        ),
    ]
    return pytest.mark.parametrize('scenario', as_params(scenarios))


class TestUnknownSelectedFinding:
    @pytest.fixture
    def harness(self, press_harness: PressHarness) -> PressHarness:
        press_harness.seed(
            *create_numbered_findings('known', 1),
            create_finding(
                finding_number=2, kind='known', text='the replacement', supersedes=('e1',)
            ),
            *create_numbered_findings('open', 1, start=3),
        )
        press_harness.pages.write('out/brief.md', PREVIOUS)
        return press_harness

    def assert_refused_without_writing(
        self, harness: PressHarness, selection: Selection, *, html: bool = False
    ) -> UnknownSelectedFindingError:
        before = harness.snapshot()
        with pytest.raises(UnknownSelectedFindingError) as raised:
            export(harness, 'brief', selection, html=html)
        assert harness.snapshot() == before
        return raised.value

    @selection_finding_id_cases()
    def test_a_finding_id_that_is_unknown_or_retired_raises_and_writes_nothing(
        self, harness: PressHarness, scenario: UnknownFindingScenario
    ) -> None:
        error = self.assert_refused_without_writing(harness, scenario.selection)

        assert error.finding_id == scenario.unknown

    def test_the_html_page_is_not_written_either(self, harness: PressHarness) -> None:
        self.assert_refused_without_writing(harness, Selection(include=('e99',)), html=True)

        assert 'out/brief.html' not in harness.pages.files

    def test_a_selection_naming_only_live_findings_exports(self, harness: PressHarness) -> None:
        export(harness, 'brief', Selection(include=('e2', 'e3'), blocking=('e3',)))

        assert harness.read_markdown('brief') != PREVIOUS


@dataclass(slots=True, kw_only=True, frozen=True)
class HiddenKindScenario:
    lens: LensName
    kind: FindingKind
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def name(self) -> str:
        return f'{self.lens}-{self.kind}'


def hidden_kind_cases() -> pytest.MarkDecorator:
    scenarios = [
        HiddenKindScenario(lens='brief', kind='next'),
        HiddenKindScenario(lens='brief', kind='hypothesis'),
        HiddenKindScenario(lens='brief', kind='resource'),
        HiddenKindScenario(lens='issue', kind='decision'),
        HiddenKindScenario(lens='handoff', kind='known'),
    ]
    return pytest.mark.parametrize('scenario', as_params(scenarios))


class TestUnshownSelectedFinding:
    @pytest.fixture
    def harness(self, press_harness: PressHarness, scenario: HiddenKindScenario) -> PressHarness:
        press_harness.seed(
            *create_numbered_findings('open', 1),
            *create_numbered_findings(scenario.kind, 1, start=2),
        )
        return press_harness

    @hidden_kind_cases()
    def test_a_finding_the_lens_has_no_section_for_is_refused_and_nothing_is_written(
        self, harness: PressHarness, scenario: HiddenKindScenario
    ) -> None:
        with pytest.raises(UnshownSelectedFindingError) as raised:
            export(harness, scenario.lens, Selection(include=('e1', 'e2')))

        assert (raised.value.finding_id, raised.value.kind) == ('e2', scenario.kind)
        assert harness.pages.files == {}

    @hidden_kind_cases()
    def test_it_stays_out_without_a_word_when_nothing_is_selected(
        self, harness: PressHarness, scenario: HiddenKindScenario
    ) -> None:
        export(harness, scenario.lens)

        assert f'{scenario.kind} number 2' not in harness.read_markdown(scenario.lens)


@dataclass(slots=True, kw_only=True, frozen=True)
class UnomittableFindingScenario:
    name: str
    omit: tuple[str, ...]
    refused: str
    marks: tuple[pytest.MarkDecorator, ...] = ()


def unomittable_finding_cases() -> pytest.MarkDecorator:
    scenarios = [
        UnomittableFindingScenario(name='never-existed', omit=('e99',), refused='e99'),
        UnomittableFindingScenario(name='retired-decision', omit=('e1',), refused='e1'),
        UnomittableFindingScenario(name='another-kind', omit=('e3',), refused='e3'),
        UnomittableFindingScenario(
            name='live-decision-then-another-kind', omit=('e2', 'e3'), refused='e3'
        ),
    ]
    return pytest.mark.parametrize('scenario', as_params(scenarios))


class TestUnomittableFinding:
    @pytest.fixture
    def harness(self, press_harness: PressHarness) -> PressHarness:
        press_harness.seed(
            *create_numbered_findings('decision', 1),
            create_finding(
                finding_number=2, kind='decision', text='the later decision', supersedes=('e1',)
            ),
            *create_numbered_findings('open', 1, start=3),
        )
        return press_harness

    @unomittable_finding_cases()
    def test_omit_refuses_what_is_not_a_live_decision_and_writes_nothing(
        self, harness: PressHarness, scenario: UnomittableFindingScenario
    ) -> None:
        with pytest.raises(UnomittableFindingError) as raised:
            export(harness, 'brief', Selection(omit=scenario.omit), html=True)

        assert raised.value.finding_id == scenario.refused
        assert harness.pages.files == {}
