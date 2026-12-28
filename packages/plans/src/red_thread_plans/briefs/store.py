"""Where the briefs live: one directory for each ticket, named after its plan."""

from dataclasses import dataclass
from pathlib import PurePath
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from red_thread_core.store import DirectoryPageStore, create_exclusive

from red_thread_plans.briefs.domain import BRIEF_SUFFIX, TICKET_FILE, count_task
from red_thread_plans.briefs.errors import BriefExistsError
from red_thread_plans.domain import BRIEF_HOME
from red_thread_plans.store import FilePlanRepository

if TYPE_CHECKING:
    from pathlib import Path


@runtime_checkable
class BriefShelf(Protocol):
    @property
    def ticket_path(self) -> Path: ...

    def find_ticket(self) -> str | None: ...

    def write_ticket(self, text: str) -> Path: ...

    def list_names(self) -> tuple[str, ...]: ...

    def read(self, name: str) -> str: ...

    def create(self, name: str, text: str) -> Path: ...


@runtime_checkable
class BriefLibrary(Protocol):
    def open(self, plan_id: str) -> BriefShelf: ...


@dataclass(slots=True, kw_only=True, frozen=True)
class DirectoryBriefShelf:
    state: Path
    plan_id: str

    @property
    def directory(self) -> Path:
        return self.state.joinpath(BRIEF_HOME, self.plan_id)

    @property
    def ticket_path(self) -> Path:
        return self.directory.joinpath(TICKET_FILE)

    def locate(self, name: str) -> Path:
        return self.directory.joinpath(f'{name}{BRIEF_SUFFIX}')

    def find_ticket(self) -> str | None:
        ticket = FilePlanRepository(path=self.ticket_path)
        return ticket.read() if ticket.exists() else None

    def write_ticket(self, text: str) -> Path:
        home = str(PurePath(BRIEF_HOME, self.plan_id))
        return DirectoryPageStore(directory=self.state, home=home).write(TICKET_FILE, text)

    def list_names(self) -> tuple[str, ...]:
        found = (path for path in self.directory.glob(f'*{BRIEF_SUFFIX}') if path.is_file())
        named = sorted(path.stem for path in found if path.name != TICKET_FILE)
        return tuple(sorted(named, key=count_task))

    def read(self, name: str) -> str:
        return FilePlanRepository(path=self.locate(name)).read()

    def create(self, name: str, text: str) -> Path:
        path = self.locate(name)
        if (error := create_exclusive(path, text)) is not None:
            raise BriefExistsError(path=path) from error
        return path


@dataclass(slots=True, kw_only=True, frozen=True)
class DirectoryBriefLibrary:
    state: Path

    def open(self, plan_id: str) -> BriefShelf:
        return DirectoryBriefShelf(state=self.state, plan_id=plan_id)
