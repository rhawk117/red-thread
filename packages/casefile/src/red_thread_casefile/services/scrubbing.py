"""The free text of a case: each secret in it named for check, and written over for a page."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from red_thread_core.dto import DTO

from red_thread_casefile.domain import (
    CASE_TEXT_FIELDS,
    ID_BREAK,
    TEXT_FIELDS,
    Citation,
    split_words,
)
from red_thread_casefile.errors import SecretInCaseError, SecretInFindingError

if TYPE_CHECKING:
    from collections.abc import Iterator

    from red_thread_core.redaction import SecretPatterns

    from red_thread_casefile.domain import Case, CaseFinding, CaseRecord, LocatedFinding

SHORTEST_LEAK = 4
LEAK_NAME = 'redacted'


class ScrubbedField(DTO, frozen=True, kw_only=True, gc=False):
    attribute: str
    name: str
    text: str


class FreeText(DTO, frozen=True, kw_only=True, gc=False):
    names: tuple[str, ...]
    code_names: tuple[str, ...] = ()


CASE_TEXT = FreeText(names=CASE_TEXT_FIELDS)


def find_free_text(finding: CaseFinding) -> FreeText:
    is_code = Citation(raw=finding.citation or '').is_code
    return FreeText(names=TEXT_FIELDS, code_names=('quote',) if is_code else ())


@dataclass(slots=True, kw_only=True, frozen=True)
class Scrubber:
    patterns: SecretPatterns

    def scrub_fields(self, record: DTO, free: FreeText) -> Iterator[ScrubbedField]:
        written = (field for field in record.fields() if field.encode_name in free.names)
        for field in written:
            text = getattr(record, field.name)
            is_code = field.encode_name in free.code_names
            scrubbed = self.patterns.scrub_text(text, is_code=is_code) if text else text
            if scrubbed != text:
                yield ScrubbedField(attribute=field.name, name=field.encode_name, text=scrubbed)

    def clean[Record: DTO](self, record: Record, free: FreeText) -> Record:
        scrubbed = self.scrub_fields(record, free)
        return record.replace_with(**{field.attribute: field.text for field in scrubbed})

    def clean_finding(self, finding: CaseFinding) -> CaseFinding:
        return self.clean(finding, find_free_text(finding))

    def find_leaks(self, case: Case) -> frozenset[str]:
        hits = self.patterns.locate(case.target)
        held = ' '.join(case.target[hit.start : hit.end] for hit in hits)
        words = (word for word in split_words(held) if len(word) >= SHORTEST_LEAK)
        return frozenset(words) & frozenset(case.id.split(ID_BREAK))

    def clean_case(self, case: Case) -> Case:
        leaks = self.find_leaks(case)
        named = (LEAK_NAME if word in leaks else word for word in case.id.split(ID_BREAK))
        return self.clean(case, CASE_TEXT).replace_with(id=ID_BREAK.join(named))

    def clean_record(self, record: CaseRecord) -> CaseRecord:
        findings = tuple(map(self.clean_finding, record.ledger.findings))
        return record.replace_with(
            case=self.clean_case(record.case),
            ledger=record.ledger.replace_with(findings=findings),
        )

    def find_case_problems(self, case: Case) -> tuple[SecretInCaseError, ...]:
        is_in_id = bool(self.find_leaks(case))
        return tuple(
            SecretInCaseError(
                field=field.name,
                scrubbed=field.text,
                is_in_id=is_in_id and field.name == 'target',
            )
            for field in self.scrub_fields(case, CASE_TEXT)
        )

    def find_finding_problems(self, located: LocatedFinding) -> tuple[SecretInFindingError, ...]:
        finding = located.finding
        return tuple(
            SecretInFindingError(location=located.location, field=field.name, scrubbed=field.text)
            for field in self.scrub_fields(finding, find_free_text(finding))
        )
