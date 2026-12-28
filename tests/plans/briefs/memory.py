"""The directory of a ticket's briefs, held in memory, and the library that opens it by plan."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from red_thread_plans.briefs.domain import count_task

if TYPE_CHECKING:
    from red_thread_plans.briefs.store import BriefShelf

HOME = Path('.red-thread/briefs')


@dataclass(slots=True, kw_only=True, frozen=True)
class MemoryBriefShelf:
    plan_id: str
    tickets: list[str] = field(default_factory=list)
    briefs: dict[str, str] = field(default_factory=dict)

    @property
    def ticket_path(self) -> Path:
        return HOME.joinpath(self.plan_id, 'ticket.md')

    def find_ticket(self) -> str | None:
        return self.tickets[-1] if self.tickets else None

    def write_ticket(self, text: str) -> Path:
        self.tickets.append(text)
        return self.ticket_path

    def list_names(self) -> tuple[str, ...]:
        return tuple(sorted(self.briefs, key=count_task))

    def read(self, name: str) -> str:
        return self.briefs[name]

    def create(self, name: str, text: str) -> Path:
        self.briefs[name] = text
        return self.ticket_path.with_name(f'{name}.md')


@dataclass(slots=True, kw_only=True, frozen=True)
class MemoryBriefLibrary:
    shelves: dict[str, MemoryBriefShelf] = field(default_factory=dict)

    def open(self, plan_id: str) -> BriefShelf:
        return self.shelves.setdefault(plan_id, MemoryBriefShelf(plan_id=plan_id))
