"""A case's target and bar, a finding's source, and the files cited: checked for secrets, once."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

import pytest
from hypothesis import given
from hypothesis import strategies as st
from red_thread_casefile.errors import SecretInCaseError, SecretInFindingError
from red_thread_casefile.services.cited import CitedFiles, ScrubbedLines
from red_thread_core.redaction import create_secret_patterns

from tests.casefile.findings.strategies import words
from tests.casefile.ledger.builders import create_finding
from tests.casefile.ledger.memory import MemorySourceTree
from tests.casefile.redaction.strategies import planted_secrets
from tests.casefile.services.fakes import CASE, create_service_harness
from tests.params import as_params

if TYPE_CHECKING:
    from red_thread_casefile.errors import CaseFileError

    from tests.casefile.redaction.strategies import Planted
    from tests.casefile.services.fakes import ServiceHarness

SOURCE = 'src/a.py'
PLAIN = 'attempts = 3'
HELD = 'password = "hunter2hunter2"'
REDACTED = 'password = "[REDACTED:secret-keyword]"'


@dataclass(slots=True, kw_only=True, frozen=True)
class CaseField:
    name: Literal['target', 'bar']
    places: str
    marks: tuple[pytest.MarkDecorator, ...] = ()


def case_field_cases() -> pytest.MarkDecorator:
    fields = [
        CaseField(name='target', places='target, and the # title line that repeats it,'),
        CaseField(name='bar', places='bar'),
    ]
    return pytest.mark.parametrize('field', as_params(fields))


class TestCaseSecrets:
    def find_problems(self, field: CaseField, text: str) -> tuple[CaseFileError, ...]:
        harness = create_service_harness()
        harness.scribe.frame(CASE.replace_with(**{field.name: text}))
        return harness.case_file.check().problems

    @case_field_cases()
    @given(planted=planted_secrets)
    def test_a_secret_is_named_by_its_field_and_never_echoed(
        self, field: CaseField, planted: Planted
    ) -> None:
        (problem,) = self.find_problems(field, f'why {planted.whole} leaked')

        assert isinstance(problem, SecretInCaseError)
        assert (problem.field, problem.scrubbed) == (field.name, f'why {planted.redacted} leaked')
        assert str(problem).startswith(f'case.md: {field.places} holds what looks like a secret')
        assert planted.whole not in str(problem)

    @case_field_cases()
    @given(text=words)
    def test_plain_words_are_no_fault(self, field: CaseField, text: str) -> None:
        assert self.find_problems(field, text) == ()

    @given(planted=planted_secrets)
    def test_a_secret_in_the_source_of_a_finding_is_named(self, planted: Planted) -> None:
        harness = create_service_harness()
        harness.seed(create_finding(source=f'ran {planted.whole}'))

        (problem,) = harness.case_file.check().problems

        assert isinstance(problem, SecretInFindingError)
        assert (problem.field, problem.scrubbed) == ('source', f'ran {planted.redacted}')


class TestCitedFiles:
    patterns = create_secret_patterns()
    line_numbers = st.lists(st.integers(1, 6), min_size=1, max_size=8)

    def cite(self, line_numbers: list[int]) -> ServiceHarness:
        harness = create_service_harness({SOURCE: (PLAIN,) * 6})
        findings = (
            create_finding(finding_number=place, citation=f'{SOURCE}:{line}', quote=PLAIN)
            for place, line in enumerate(line_numbers, 1)
        )
        harness.seed(*findings)
        return harness

    @given(cited=line_numbers)
    def test_a_file_is_read_once_however_often_it_is_cited(self, cited: list[int]) -> None:
        harness = self.cite(cited)

        checked = harness.case_file.check()

        assert [found.state for found in checked.citation_checks] == ['ok'] * len(cited)
        assert harness.tree.reads == [SOURCE]

    def test_only_the_line_looked_at_is_scrubbed(self) -> None:
        lines = ScrubbedLines(lines=(PLAIN, HELD, HELD), patterns=self.patterns)

        assert lines[1] == REDACTED
        assert lines.scrubbed == {1: REDACTED}

    def test_every_line_is_scrubbed_when_the_whole_file_is_looked_through(self) -> None:
        lines = ScrubbedLines(lines=(PLAIN, HELD), patterns=self.patterns)

        assert list(lines) == [PLAIN, REDACTED]

    def test_a_missing_file_is_asked_for_once(self) -> None:
        tree = MemorySourceTree()
        files = CitedFiles(tree=tree, patterns=self.patterns)

        assert [files.read(SOURCE), files.read(SOURCE)] == [None, None]
        assert tree.reads == [SOURCE]
