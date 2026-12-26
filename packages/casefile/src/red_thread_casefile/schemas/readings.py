"""What reading a case gives: the findings and the faults of each file, then of the whole case."""

from operator import attrgetter
from typing import TYPE_CHECKING

from red_thread_core.dto import DTO
from red_thread_core.lines import Line

from red_thread_casefile.domain import Case, CaseLedger, CaseRecord, LocatedFinding
from red_thread_casefile.errors import CaseFileError, MalformedCaseError

if TYPE_CHECKING:
    from collections.abc import Iterable

type Problems = tuple[CaseFileError, ...]
type Reading = LocatedFinding | CaseFileError


class FileReading(DTO, frozen=True, kw_only=True, gc=False):
    located: tuple[LocatedFinding, ...] = ()
    problems: Problems = ()


class Front(DTO, frozen=True, kw_only=True, gc=False):
    body: tuple[Line, ...]
    case: Case | None = None
    problems: Problems = ()


class CaseReading(DTO, frozen=True, kw_only=True, gc=False):
    case: Case | None
    located: tuple[LocatedFinding, ...]
    problems: Problems

    @property
    def ledger(self) -> CaseLedger:
        return CaseLedger(findings=tuple(map(attrgetter('finding'), self.located)))


def split_readings(readings: Iterable[Reading]) -> FileReading:
    held = tuple(readings)
    return FileReading(
        located=tuple(item for item in held if isinstance(item, LocatedFinding)),
        problems=tuple(item for item in held if not isinstance(item, LocatedFinding)),
    )


def load_record(reading: CaseReading) -> CaseRecord | MalformedCaseError:
    if reading.case is None or reading.problems:
        return MalformedCaseError(problems=reading.problems)
    return CaseRecord(case=reading.case, ledger=reading.ledger)
