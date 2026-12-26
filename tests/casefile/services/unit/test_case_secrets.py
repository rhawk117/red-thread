"""A case's target and bar, a finding's source and quote, and the files cited: checked, once."""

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
    from red_thread_casefile.domain import Case
    from red_thread_casefile.errors import CaseFileError
    from red_thread_casefile.policy import CitationState

    from tests.casefile.redaction.strategies import Planted
    from tests.casefile.services.fakes import ServiceHarness

SOURCE = 'src/a.py'
ABSENT = 'src/b.py'
PLAIN = 'attempts = 3'
HELD = 'password = "hunter2hunter2"'
REDACTED = 'password = "[REDACTED:secret-keyword]"'
SIGNATURE = 'def parse_marker(tokenizer: Tokenizer) -> MarkerItem:'
OLD_QUOTE = 'def parse_marker(tokenizer: [REDACTED:secret-keyword] -> MarkerItem:'
SETTING = 'password: CorrectHorse'


@dataclass(slots=True, kw_only=True, frozen=True)
class QuotedLine:
    name: str
    path: str
    line: str
    quote: str
    state: CitationState
    marks: tuple[pytest.MarkDecorator, ...] = ()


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


def quoted_line_cases() -> pytest.MarkDecorator:
    literal = 'def refresh(token: Literal["access", "refresh"]) -> str: ...'
    quotes = [
        QuotedLine(name='type', path=SOURCE, line=SIGNATURE, quote=SIGNATURE, state='ok'),
        QuotedLine(name='literal-type', path=SOURCE, line=literal, quote=literal, state='ok'),
        QuotedLine(name='old-quote', path=SOURCE, line=SIGNATURE, quote=OLD_QUOTE, state='ok'),
        QuotedLine(name='redacted', path=SOURCE, line=HELD, quote=REDACTED, state='ok'),
        QuotedLine(
            name='secret-taken-out',
            path='compose.yaml',
            line='password: ${DB_PASSWORD}',
            quote='password: [REDACTED:secret-keyword]',
            state='changed',
        ),
    ]
    return pytest.mark.parametrize('quoted', as_params(quotes))


class TestCaseSecrets:
    passwords = st.from_regex(r'[a-z]{5,9}[0-9][a-z]{6,9}[0-9]{1,3}', fullmatch=True)

    def find_case_problems(self, case: Case) -> tuple[CaseFileError, ...]:
        harness = create_service_harness()
        harness.scribe.frame(case)
        return harness.case_file.check().problems

    def find_problems(self, field: CaseField, text: str) -> tuple[CaseFileError, ...]:
        return self.find_case_problems(CASE.replace_with(**{field.name: text}))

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

    @given(password=passwords)
    def test_a_secret_that_named_the_case_is_said_to_be_in_its_id(self, password: str) -> None:
        held = CASE.replace_with(id=f'20261121-why-{password}-leaked')

        (named,) = self.find_case_problems(held.replace_with(target=f'why token={password} leaked'))
        (unnamed,) = self.find_case_problems(CASE.replace_with(target=f'token={password}'))

        assert 'The case id holds it too' in str(named)
        assert password not in str(named)
        assert 'The case id' not in str(unnamed)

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


class TestQuotedLines:
    def cite(self, path: str, line: str, quote: str) -> ServiceHarness:
        harness = create_service_harness({path: (line,)})
        harness.seed(create_finding(citation=f'{path}:1', quote=quote))
        return harness

    def find_leaks(self, harness: ServiceHarness) -> dict[str, str]:
        problems = harness.case_file.check().problems
        leaks = (problem for problem in problems if isinstance(problem, SecretInFindingError))
        return {leak.field: leak.scrubbed for leak in leaks}

    @quoted_line_cases()
    def test_a_quote_without_a_secret_is_compared_with_the_line_it_cites(
        self, quoted: QuotedLine
    ) -> None:
        harness = self.cite(quoted.path, quoted.line, quoted.quote)

        (check,) = harness.case_file.check().citation_checks

        assert check.state == quoted.state
        assert self.find_leaks(harness) == {}

    def test_a_word_that_reads_as_a_type_is_a_secret_in_a_file_that_holds_no_code(self) -> None:
        harness = self.cite('conf/app.yaml', SETTING, SETTING)

        assert self.find_leaks(harness) == {'quote': 'password: [REDACTED:secret-keyword]'}


class TestCitedFiles:
    line_numbers = st.lists(st.integers(1, 6), min_size=1, max_size=8)

    @pytest.fixture
    def tree(self) -> MemorySourceTree:
        return MemorySourceTree(files={SOURCE: (PLAIN, HELD, HELD)})

    @pytest.fixture
    def files(self, tree: MemorySourceTree) -> CitedFiles:
        return CitedFiles(tree=tree, patterns=create_secret_patterns())

    @pytest.fixture
    def lines(self) -> ScrubbedLines:
        return ScrubbedLines(lines=(PLAIN, HELD, HELD), patterns=create_secret_patterns())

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

    def test_only_the_line_looked_at_is_scrubbed(self, lines: ScrubbedLines) -> None:
        assert lines[1] == REDACTED
        assert lines.scrubbed == {1: REDACTED}

    def test_every_line_is_scrubbed_when_the_whole_file_is_looked_through(
        self, lines: ScrubbedLines
    ) -> None:
        assert list(lines) == [PLAIN, REDACTED, REDACTED]

    def test_a_missing_file_is_asked_for_once(
        self, files: CitedFiles, tree: MemorySourceTree
    ) -> None:
        assert [files.read(ABSENT), files.read(ABSENT)] == [None, None]
        assert tree.reads == [ABSENT]
