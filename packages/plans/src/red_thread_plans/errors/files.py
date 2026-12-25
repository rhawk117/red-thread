"""The files a plan needs that are missing, misplaced or not readable: its own and its cases'."""

from typing import TYPE_CHECKING

from red_thread_plans.errors.base import PlanError

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from red_thread_casefile.errors import CaseFileError

STATE = '.red-thread'


def name_case(alias: str | None, case_id: str) -> str:
    return case_id if alias is None else f'{alias} ({case_id})'


class UnreadableTextError(PlanError):
    def __init__(self, *, path: Path) -> None:
        self.path = path
        super().__init__(f'{path} is not UTF-8 text. Save it as UTF-8, then run this again.')


class MisplacedFileError(PlanError):
    def __init__(self, *, path: Path) -> None:
        self.path = path
        super().__init__(
            f'{path} is not where init writes a plan or an epic, which is'
            f' {STATE}/tickets/<plan-id>/plan.md or {STATE}/epics/<epic-id>/epic.md. Pass the path'
            ' that init printed.'
        )


class PlanExistsError(PlanError):
    def __init__(self, *, path: Path) -> None:
        self.path = path
        super().__init__(f'{path} already exists. Edit it, or give init another --slug.')


class MissingPlanError(PlanError):
    def __init__(self, *, path: Path) -> None:
        self.path = path
        super().__init__(f'there is no file at {path}. Pass the {path.name} that init printed.')


class UnknownCaseError(PlanError):
    def __init__(self, *, alias: str | None, case_id: str, state: Path | None = None) -> None:
        self.alias = alias
        self.case_id = case_id
        self.state = state
        super().__init__(
            f'case {name_case(alias, case_id)} is not under {state or STATE}/: there is no'
            f' {case_id}/case.md there. Write the id of a case that is there, which is the name of'
            ' its directory.'
        )


class CasePathError(PlanError):
    def __init__(self, *, alias: str | None, case_id: str, name: str) -> None:
        self.alias = alias
        self.case_id = case_id
        self.name = name
        super().__init__(
            f'case {name_case(alias, case_id)} is a path, and a plan names a case by its id. Give'
            f' the id alone: {name}.'
        )


class UnknownCasePathError(PlanError):
    def __init__(self, *, alias: str | None, case_id: str, state: Path | None = None) -> None:
        self.alias = alias
        self.case_id = case_id
        self.state = state
        super().__init__(
            f'case {name_case(alias, case_id)} is a path that leads to no case in'
            f' {state or STATE}/. Write the id of a case that is there, which is the name of its'
            ' directory.'
        )


class UnreadableCaseError(PlanError):
    def __init__(self, *, directory: Path, problems: Sequence[CaseFileError]) -> None:
        self.directory = directory
        self.problems = tuple(problems)
        listed = '\n'.join(f'- {problem}' for problem in self.problems)
        super().__init__(
            f'the case in {directory} cannot be read. Fix each fault below, then run'
            f' redthread-casefile check on it.\n{listed}'
        )
