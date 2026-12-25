"""The free text of a case: each secret in it named for check, and written over for a page."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from red_thread_core.dto import DTO

from red_thread_casefile.domain import CASE_TEXT_FIELDS, TEXT_FIELDS
from red_thread_casefile.errors import SecretInCaseError, SecretInFindingError

if TYPE_CHECKING:
    from collections.abc import Iterator

    from red_thread_core.redaction import SecretPatterns

    from red_thread_casefile.domain import Case, CaseFinding, CaseRecord, LocatedFinding


class ScrubbedField(DTO, frozen=True, kw_only=True, gc=False):
    attribute: str
    name: str
    text: str


@dataclass(slots=True, kw_only=True, frozen=True)
class Scrubber:
    patterns: SecretPatterns

    def scrub_fields(self, record: DTO, names: tuple[str, ...]) -> Iterator[ScrubbedField]:
        written = (field for field in record.fields() if field.encode_name in names)
        for field in written:
            text = getattr(record, field.name)
            scrubbed = self.patterns.scrub_text(text) if text else text
            if scrubbed != text:
                yield ScrubbedField(attribute=field.name, name=field.encode_name, text=scrubbed)

    def clean[Record: DTO](self, record: Record, names: tuple[str, ...]) -> Record:
        scrubbed = self.scrub_fields(record, names)
        return record.replace_with(**{field.attribute: field.text for field in scrubbed})

    def clean_finding(self, finding: CaseFinding) -> CaseFinding:
        return self.clean(finding, TEXT_FIELDS)

    def clean_record(self, record: CaseRecord) -> CaseRecord:
        findings = tuple(map(self.clean_finding, record.ledger.findings))
        return record.replace_with(
            case=self.clean(record.case, CASE_TEXT_FIELDS),
            ledger=record.ledger.replace_with(findings=findings),
        )

    def find_case_problems(self, case: Case) -> tuple[SecretInCaseError, ...]:
        return tuple(
            SecretInCaseError(field=field.name, scrubbed=field.text)
            for field in self.scrub_fields(case, CASE_TEXT_FIELDS)
        )

    def find_finding_problems(self, located: LocatedFinding) -> tuple[SecretInFindingError, ...]:
        return tuple(
            SecretInFindingError(location=located.location, field=field.name, scrubbed=field.text)
            for field in self.scrub_fields(located.finding, TEXT_FIELDS)
        )
