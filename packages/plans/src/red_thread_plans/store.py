"""Where a plan or an epic lives: one Markdown file each, and the cases beside it."""

from dataclasses import dataclass
from pathlib import PurePath
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from red_thread_casefile.domain import STATE_DIRECTORY
from red_thread_casefile.errors import MalformedCaseError
from red_thread_casefile.schemas import CaseFileSchema, load_record
from red_thread_casefile.store import DirectoryCaseRepository
from red_thread_core.store import create_exclusive, read_document

from red_thread_plans.domain import BRIEF_HOME, EPIC_HOME, TICKET_HOME
from red_thread_plans.errors import (
    MissingPlanError,
    PlanExistsError,
    UnreadableCaseError,
    UnreadableTextError,
)

if TYPE_CHECKING:
    from pathlib import Path

    from red_thread_casefile.domain import CaseRecord
    from red_thread_core.codec import Codec

NOT_CASES = frozenset({'.', '..', BRIEF_HOME, EPIC_HOME, TICKET_HOME, 'plans'})
PLACES = (f'{STATE_DIRECTORY}/{TICKET_HOME}/*/*', f'{STATE_DIRECTORY}/{EPIC_HOME}/*/*')


def is_placed(path: Path) -> bool:
    return any(map(path.match, PLACES))


@runtime_checkable
class PlanRepository(Protocol):
    @property
    def path(self) -> Path: ...

    def exists(self) -> bool: ...

    def read(self) -> str: ...

    def create(self, text: str) -> Path: ...


@runtime_checkable
class CaseShelf(Protocol):
    def find(self, case_id: str) -> CaseRecord | None: ...


@dataclass(slots=True, kw_only=True, frozen=True)
class FilePlanRepository:
    path: Path

    def exists(self) -> bool:
        return self.path.is_file()

    def read(self) -> str:
        if not self.exists():
            raise MissingPlanError(path=self.path)

        try:
            return read_document(self.path)
        except UnicodeDecodeError as error:
            raise UnreadableTextError(path=self.path) from error

    def create(self, text: str) -> Path:
        if (error := create_exclusive(self.path, text)) is not None:
            raise PlanExistsError(path=self.path) from error
        return self.path


def is_case_name(case_id: str) -> bool:
    return PurePath(case_id).name == case_id and case_id not in NOT_CASES


@dataclass(slots=True, kw_only=True, frozen=True)
class DirectoryCaseShelf:
    state: Path
    codec: Codec

    def find(self, case_id: str) -> CaseRecord | None:
        if not is_case_name(case_id):
            return None

        directory = self.state.joinpath(case_id)
        repository = DirectoryCaseRepository(directory=directory)
        if not repository.exists():
            return None

        record = load_record(CaseFileSchema(codec=self.codec).read(repository.read()))
        if isinstance(record, MalformedCaseError):
            raise UnreadableCaseError(directory=directory, problems=record.problems) from record

        return record
