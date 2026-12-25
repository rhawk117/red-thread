"""How a cited finding stands in an issue: where it was recorded, and what replaced it."""

from typing import TYPE_CHECKING

import pytest
from red_thread_casefile.domain import FINDING_KINDS
from red_thread_casefile.views import Annotator
from red_thread_plans.issues.schemas import FindingScribe
from red_thread_plans.packaged import load_issue_wording

from tests.casefile.ledger.builders import create_valid_finding
from tests.casefile.ledger.memory import HEAD

if TYPE_CHECKING:
    from red_thread_casefile.domain import FindingKind

ELSEWHERE = 'f' * 40
CITED = 'C1.e1'


def perishable_kind_cases() -> pytest.MarkDecorator:
    kinds = [kind for kind in FINDING_KINDS if kind != 'decision']
    return pytest.mark.parametrize('kind', [pytest.param(kind, id=kind) for kind in kinds])


def finding_kind_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('kind', [pytest.param(kind, id=kind) for kind in FINDING_KINDS])


class TestFindingScribe:
    wording = load_issue_wording()

    def write_line(self, kind: FindingKind, recorded: str) -> str:
        finding = create_valid_finding(kind).replace_with(head=recorded)
        scribe = FindingScribe(
            findings={CITED: finding}, annotator=Annotator(head=HEAD), wording=self.wording
        )
        (line,) = scribe.write_cited((f'It holds ({CITED}).',))
        return line

    @pytest.mark.regression
    @perishable_kind_cases()
    def test_a_finding_of_another_commit_names_it_beside_how_it_stands(
        self, kind: FindingKind
    ) -> None:
        line = self.write_line(kind, ELSEWHERE)

        assert f'({self.wording.kinds[kind]}; recorded at {ELSEWHERE[:7]}' in line
        assert 'lead' not in line

    @pytest.mark.regression
    def test_a_decision_holds_at_every_commit(self) -> None:
        assert self.write_line('decision', ELSEWHERE) == self.write_line('decision', HEAD)

    @finding_kind_cases()
    def test_a_finding_of_the_same_commit_names_none(self, kind: FindingKind) -> None:
        assert 'recorded at' not in self.write_line(kind, HEAD)

    @pytest.mark.regression
    def test_a_finding_a_later_one_replaced_keeps_its_line(self) -> None:
        scribe = FindingScribe(findings={}, annotator=Annotator(head=HEAD), wording=self.wording)

        assert scribe.write_cited((f'It held ({CITED}).',)) == (
            f'- {self.wording.retired} [{CITED}]',
        )
