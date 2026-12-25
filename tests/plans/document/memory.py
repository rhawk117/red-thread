"""The files a planner reads, held in memory: a plan or an epic at its path, and the cases."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from red_thread_plans.errors import MissingPlanError, PlanExistsError

if TYPE_CHECKING:
    from pathlib import Path

    from red_thread_casefile.domain import CaseRecord

type Texts = dict[Path, str]


@dataclass(slots=True, kw_only=True, frozen=True)
class MemoryPlanRepository:
    path: Path
    texts: Texts = field(default_factory=dict)

    def exists(self) -> bool:
        return self.path in self.texts

    def read(self) -> str:
        if not self.exists():
            raise MissingPlanError(path=self.path)
        return self.texts[self.path]

    def create(self, text: str) -> Path:
        if self.exists():
            raise PlanExistsError(path=self.path)
        self.texts[self.path] = text
        return self.path


@dataclass(slots=True, kw_only=True, frozen=True)
class MemoryCaseShelf:
    records: dict[str, CaseRecord] = field(default_factory=dict)

    def find(self, case_id: str) -> CaseRecord | None:
        return self.records.get(case_id)
