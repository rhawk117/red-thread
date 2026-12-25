"""The plans an epic's tickets name, each opened from its own directory under tickets/."""

from dataclasses import dataclass
from pathlib import PurePath
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from red_thread_plans.domain import PLAN_FILE

if TYPE_CHECKING:
    from pathlib import Path

    from red_thread_plans.factory import Plans
    from red_thread_plans.services import Planner


@runtime_checkable
class TicketShelf(Protocol):
    def find(self, plan_id: str) -> Planner | None: ...

    def list_plan_ids(self) -> tuple[str, ...]: ...


@dataclass(slots=True, kw_only=True, frozen=True)
class DirectoryTicketShelf:
    home: Path
    plans: Plans

    def find(self, plan_id: str) -> Planner | None:
        if PurePath(plan_id).name != plan_id:
            return None

        path = self.home.joinpath(plan_id, PLAN_FILE)
        return self.plans.open_planner(path) if path.is_file() else None

    def list_plan_ids(self) -> tuple[str, ...]:
        return tuple(sorted(path.parent.name for path in self.home.glob(f'*/{PLAN_FILE}')))
