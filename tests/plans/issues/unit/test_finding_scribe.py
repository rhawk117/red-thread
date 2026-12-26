"""How a cited finding stands in an issue: where it was recorded, and what replaced it."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_casefile.domain import FINDING_KINDS
from red_thread_casefile.views import Annotator
from red_thread_plans.issues.schemas import FindingScribe
from red_thread_plans.packaged import load_issue_wording

from tests.casefile.findings.strategies import words
from tests.casefile.ledger.builders import create_valid_finding
from tests.casefile.ledger.memory import HEAD
from tests.core.writers.reading import read_markdown
from tests.params import as_params
from tests.plans.issues.cases import finding_kind_cases

if TYPE_CHECKING:
    from red_thread_casefile.domain import FindingKind

ELSEWHERE = 'f' * 40
CITED = 'C1.e1'


def perishable_kind_cases() -> pytest.MarkDecorator:
    kinds = [kind for kind in FINDING_KINDS if kind != 'decision']
    return pytest.mark.parametrize('kind', [pytest.param(kind, id=kind) for kind in kinds])


@dataclass(slots=True, kw_only=True, frozen=True)
class LostGround:
    name: str
    rests_on: str
    shown: str
    is_lost: bool
    marks: tuple[pytest.MarkDecorator, ...] = ()


def lost_ground_cases() -> pytest.MarkDecorator:
    grounds = [
        LostGround(
            name='retired', rests_on='it waits (T2.e7)', shown='it waits (C1.T2.e7)', is_lost=True
        ),
        LostGround(
            name='live', rests_on='it waits (T2.e8)', shown='it waits (C1.T2.e8)', is_lost=False
        ),
        LostGround(
            name='retired-in-another-case',
            rests_on='it waits (e3)',
            shown='it waits (C1.e3)',
            is_lost=False,
        ),
        LostGround(name='words-only', rests_on='it waits', shown='it waits', is_lost=False),
    ]
    return pytest.mark.parametrize('ground', as_params(grounds))


class TestFindingScribe:
    wording = load_issue_wording()
    phrases = st.lists(words, min_size=2, max_size=3)

    def write_line(
        self, kind: FindingKind, recorded: str, citation: str | None = 'src/pool.py:41'
    ) -> str:
        finding = create_valid_finding(kind).replace_with(head=recorded, citation=citation)
        scribe = FindingScribe(
            findings={CITED: finding}, annotator=Annotator(head=HEAD), wording=self.wording
        )
        (line,) = scribe.write_cited((f'It holds ({CITED}).',))
        return line

    @perishable_kind_cases()
    def test_a_finding_of_another_commit_names_it_beside_how_it_stands(
        self, kind: FindingKind
    ) -> None:
        line = self.write_line(kind, ELSEWHERE)

        assert f'({self.wording.kinds[kind]}; recorded at {ELSEWHERE[:7]}' in line
        assert 'lead' not in line

    def test_a_decision_holds_at_every_commit(self) -> None:
        assert self.write_line('decision', ELSEWHERE) == self.write_line('decision', HEAD)

    def test_a_page_reads_the_same_at_every_commit(self) -> None:
        page = 'https://example.com/docs/pool#retries'

        elsewhere = self.write_line('known', ELSEWHERE, page)

        assert elsewhere == self.write_line('known', HEAD, page)

    @finding_kind_cases()
    def test_a_finding_of_the_same_commit_names_none(self, kind: FindingKind) -> None:
        assert 'recorded at' not in self.write_line(kind, HEAD)

    @pytest.mark.regression
    @given(phrases=phrases)
    @example(phrases=['a page of', '- another release'])
    @example(phrases=['t', 't'])
    @example(phrases=['0', 'e1'])
    def test_a_caveat_over_several_lines_stays_on_the_line_of_its_finding(
        self, phrases: list[str]
    ) -> None:
        finding = create_valid_finding('hypothesis').replace_with(
            rests_on='\n'.join(phrases), refuted_if='\n'.join(phrases)
        )
        scribe = FindingScribe(
            findings={CITED: finding}, annotator=Annotator(head=HEAD), wording=self.wording
        )

        (line,) = scribe.write_cited((f'It holds ({CITED}).',))

        caveat = f': {" ".join(phrases)}'
        shown = read_markdown(line).replace('C1.', '')
        assert shown.count(caveat.replace('C1.', '')) == len(('rests on', 'refuted if'))
        assert '\n' not in line

    @lost_ground_cases()
    def test_a_finding_whose_ground_was_replaced_says_so(self, ground: LostGround) -> None:
        finding = create_valid_finding('open').replace_with(rests_on=ground.rests_on)
        scribe = FindingScribe(
            findings={CITED: finding},
            annotator=Annotator(head=HEAD),
            wording=self.wording,
            retired=frozenset({'C1.T2.e7', 'C2.e3'}),
        )

        (line,) = scribe.write_cited((f'It holds ({CITED}).',))

        assert (self.wording.rests_on_retired in line) is ground.is_lost
        assert f'rests on: {ground.shown}' in line

    def test_a_finding_a_later_one_replaced_keeps_its_line(self) -> None:
        scribe = FindingScribe(findings={}, annotator=Annotator(head=HEAD), wording=self.wording)

        assert scribe.write_cited((f'It held ({CITED}).',)) == (
            f'- {self.wording.retired} [{CITED}]',
        )
