"""The faults in the Risks section: text no risk holds, and a risk without its three parts."""

from typing import TYPE_CHECKING

from red_thread_plans.errors.base import PlanError

if TYPE_CHECKING:
    from red_thread_plans.domain import Risk, RiskPart


class StrayRiskError(PlanError):
    def __init__(self, *, line: int) -> None:
        self.line = line
        super().__init__(
            f'line {line}: this line under "## Risks" is neither a risk nor one of its parts. Write'
            ' a risk as "- R1: " and what could go wrong, with one "  - signal: ", one'
            ' "  - tasks: " and one "  - handling: " nested below it, and fold anything else into'
            ' those lines. With no risk, leave the section empty, or write only None, or "None: "'
            ' and the reason.'
        )


class RepeatedRiskError(PlanError):
    def __init__(self, *, risk: Risk) -> None:
        self.risk = risk.name
        self.line = risk.line
        super().__init__(
            f'line {risk.line}: another risk is named {risk.name} already. Number each risk once.'
        )


class MalformedRiskTasksError(PlanError):
    def __init__(self, *, risk: Risk) -> None:
        self.risk = risk.name
        self.line = risk.line
        self.tasks = risk.parts.get('tasks', '')
        super().__init__(
            f'line {risk.line}: {risk.name} touches tasks {self.tasks!r}. Write only the numbers'
            ' under "## Tasks", joined by commas, or all.'
        )


class IncompleteRiskError(PlanError):
    def __init__(self, *, risk: Risk) -> None:
        self.risk = risk.name
        self.line = risk.line
        self.missing: tuple[RiskPart, ...] = risk.missing
        named = ', '.join(f'"  - {part}: "' for part in self.missing)
        super().__init__(f'line {risk.line}: {risk.name} lacks {named}. Nest it below the risk.')


class UnknownHandlingError(PlanError):
    def __init__(self, *, risk: Risk) -> None:
        self.risk = risk.name
        self.line = risk.line
        self.handling = risk.handling
        super().__init__(
            f'line {risk.line}: {risk.name} is handled by {risk.handling!r}. Open the handling with'
            ' the one the owner chose: accept, mitigate or you intervene.'
        )


class UnknownRiskTaskError(PlanError):
    def __init__(self, *, risk: Risk, task: int) -> None:
        self.risk = risk.name
        self.line = risk.line
        self.task = task
        super().__init__(
            f'line {risk.line}: {risk.name} touches task {task}, which is not a number under'
            ' "## Tasks". Name the tasks it touches, or all.'
        )
