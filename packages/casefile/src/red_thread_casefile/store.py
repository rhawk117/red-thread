"""Where a case lives on disk: case.md, and one Markdown file per thread under threads/."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from red_thread_core.store import create_exclusive, guard_access, read_document

from red_thread_casefile.domain import (
    CASE_FILE,
    THREAD_HOME,
    THREAD_NAME,
    THREAD_SUFFIX,
    LedgerSource,
    order_thread,
)
from red_thread_casefile.errors import CaseExistsError, CaseNotFoundError, UndecodableFileError

if TYPE_CHECKING:
    from pathlib import Path

UNNUMBERED = 0
THREAD_FILES = f'*{THREAD_SUFFIX}'


@runtime_checkable
class CaseRepository(Protocol):
    def exists(self) -> bool: ...

    def create(self, text: str) -> None: ...

    def read(self) -> tuple[LedgerSource, ...]: ...


def order_thread_file(path: Path) -> tuple[bool, int, str]:
    numbered = THREAD_NAME.fullmatch(path.stem) is not None
    number = order_thread(path.stem) if numbered else UNNUMBERED
    return (not numbered, number, path.name)


@dataclass(slots=True, kw_only=True, frozen=True)
class DirectoryCaseRepository:
    directory: Path

    @property
    def case_file(self) -> Path:
        return self.directory.joinpath(CASE_FILE)

    @property
    def thread_home(self) -> Path:
        return self.directory.joinpath(THREAD_HOME)

    def exists(self) -> bool:
        return self.case_file.is_file()

    def create(self, text: str) -> None:
        with guard_access(self.case_file, 'written'):
            self.thread_home.mkdir(parents=True, exist_ok=True)
        if (error := create_exclusive(self.case_file, text)) is not None:
            raise CaseExistsError(case_id=self.directory.name) from error

    def read_source(self, path: Path) -> LedgerSource:
        name = path.relative_to(self.directory).as_posix()
        thread = None if path == self.case_file else path.stem
        try:
            text = read_document(path)
        except UnicodeDecodeError as error:
            raise UndecodableFileError(path=path) from error
        return LedgerSource(name=name, thread=thread, text=text)

    def list_threads(self) -> list[Path]:
        if not self.thread_home.exists():
            return []

        with guard_access(self.thread_home, 'read'):
            found = [path for path in self.thread_home.iterdir() if path.match(THREAD_FILES)]
        return sorted(found, key=order_thread_file)

    def list_files(self) -> tuple[Path, ...]:
        return (self.case_file, *self.list_threads())

    def read(self) -> tuple[LedgerSource, ...]:
        if not self.exists():
            raise CaseNotFoundError(path=self.directory)
        return tuple(map(self.read_source, self.list_files()))
