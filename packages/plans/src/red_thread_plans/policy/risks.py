"""What makes a listed risk sound: its own name, its three parts, and tasks the plan has."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from red_thread_plans.errors import (
    IncompleteRiskError,
    MalformedRiskTasksError,
    RepeatedRiskError,
    UnknownHandlingError,
    UnknownRiskTaskError,
)

if TYPE_CHECKING:
    from red_thread_plans.domain import Risk
    from red_thread_plans.errors import PlanError


@dataclass(slots=True, kw_only=True, frozen=True)
class RiskPolicy:
    risk: Risk
    task_numbers: frozenset[int]
    taken: frozenset[str] = frozenset()

    def get_risk_problem(self) -> PlanError | None:
        if self.risk.name in self.taken:
            return RepeatedRiskError(risk=self.risk)

        if self.risk.missing:
            return IncompleteRiskError(risk=self.risk)

        if not self.risk.has_known_handling:
            return UnknownHandlingError(risk=self.risk)

        return self.get_tasks_problem()

    def get_tasks_problem(self) -> MalformedRiskTasksError | UnknownRiskTaskError | None:
        if not self.risk.has_task_list:
            return MalformedRiskTasksError(risk=self.risk)

        unknown = next((task for task in self.risk.tasks if task not in self.task_numbers), None)
        if unknown is not None:
            return UnknownRiskTaskError(risk=self.risk, task=unknown)

        return None
