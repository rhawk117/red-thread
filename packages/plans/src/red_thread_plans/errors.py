"""Every way a plan is refused, worded as the fix to apply."""

from typing import TYPE_CHECKING

from red_thread_core.errors import RedThreadError

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from red_thread_casefile.domain import FindingKind

    from red_thread_plans.domain import Risk, RiskPart

FIELDS = 'id, title, status, revision, created, head, cases, lights, branch, epic and issue'
QUOTING = (
    'Quote a value that holds ": " or " #", or that starts with a quote mark, a bracket or "*"'
)


class PlanError(RedThreadError):
    pass


class PlanShapeError(PlanError):
    def __init__(self, *, reason: str, hint: str | None = None) -> None:
        self.reason = reason
        self.hint = hint
        fix = hint or f'Keep the frontmatter that init wrote: the keys {FIELDS}. {QUOTING}'
        super().__init__(f'the plan cannot be read: {reason}. {fix}.')


class UnreadableTextError(PlanError):
    def __init__(self, *, path: Path) -> None:
        self.path = path
        super().__init__(f'{path} is not UTF-8 text. Save it as UTF-8, then run this again.')


class MisplacedFileError(PlanError):
    def __init__(self, *, path: Path) -> None:
        self.path = path
        super().__init__(
            f'{path} is not where init writes a {path.name}, in a directory of its own two levels'
            ' under .red-thread/. Pass the path that init printed.'
        )


class PlanRejectedError(PlanError):
    def __init__(self, *, problems: Sequence[PlanError]) -> None:
        self.problems = tuple(problems)
        listed = '\n'.join(f'- {problem}' for problem in self.problems)
        super().__init__(
            f'the plan is not sound. Fix each problem below, then check again.\n{listed}'
        )


class PlanExistsError(PlanError):
    def __init__(self, *, path: Path) -> None:
        self.path = path
        super().__init__(f'{path} already exists. Edit it, or give init another --slug.')


class MissingPlanError(PlanError):
    def __init__(self, *, path: Path) -> None:
        self.path = path
        super().__init__(f'there is no file at {path}. Pass the {path.name} that init printed.')


class NoCasesError(PlanError):
    def __init__(self) -> None:
        super().__init__(
            'no case is named. Pass --case once for each case under .red-thread/ the work rests on.'
        )


class UnknownCaseError(PlanError):
    def __init__(self, *, alias: str | None, case_id: str) -> None:
        self.alias = alias
        self.case_id = case_id
        named = case_id if alias is None else f'{alias} ({case_id})'
        super().__init__(
            f'case {named} is not under .red-thread/. Name a case directory that exists there.'
        )


class InvalidTitleError(PlanError):
    def __init__(self, *, title: str, reason: str) -> None:
        self.title = title
        self.reason = reason
        super().__init__(
            f'title {title!r} {reason}. Write one line that says what the work delivers: it'
            ' becomes the title of the issue.'
        )


class InvalidBranchError(PlanError):
    def __init__(self, *, field: str, branch: str) -> None:
        self.field = field
        self.branch = branch
        super().__init__(f'{field} {branch!r} is not the name of a branch git would take.')


class UnknownSectionError(PlanError):
    def __init__(self, *, title: str, line: int, known: Sequence[str]) -> None:
        self.title = title
        self.line = line
        listed = ', '.join(known)
        super().__init__(
            f'line {line}: "## {title}" is not a section of this file, so nothing reads it. Move'
            f' its text into one of these, under "### " if it needs a heading: {listed}.'
        )


class RepeatedSectionError(PlanError):
    def __init__(self, *, title: str, line: int) -> None:
        self.title = title
        self.line = line
        super().__init__(
            f'line {line}: "## {title}" is there twice, and only the first is read. Merge the two.'
        )


class MissingSectionError(PlanError):
    def __init__(self, *, title: str) -> None:
        self.title = title
        super().__init__(f'there is no "## {title}" section. Put the heading back.')


class EmptySectionError(PlanError):
    def __init__(self, *, title: str, line: int) -> None:
        self.title = title
        self.line = line
        super().__init__(f'line {line}: "## {title}" is empty. Write it before checking.')


class NoCriteriaError(PlanError):
    def __init__(self, *, line: int) -> None:
        self.line = line
        super().__init__(
            f'line {line}: "## Acceptance" has no criterion. Write each as a line that starts'
            ' with "- ".'
        )


class GroundlessCriterionError(PlanError):
    def __init__(self, *, line: int) -> None:
        self.line = line
        super().__init__(
            f'line {line}: this criterion names no finding. End it with the finding ids of the '
            'decision or known findings that require it, such as (C1.e4, C1.e2).'
        )


class UnknownFindingError(PlanError):
    def __init__(self, *, line: int, finding_id: str) -> None:
        self.line = line
        self.finding_id = finding_id
        super().__init__(
            f'line {line}: {finding_id} is not a finding of its case. Check the finding id.'
        )


class RetiredFindingError(PlanError):
    def __init__(self, *, line: int, finding_id: str) -> None:
        self.line = line
        self.finding_id = finding_id
        super().__init__(
            f'line {line}: {finding_id} was retired by a later finding. '
            'Name the finding that replaced it.'
        )


class WrongFindingKindError(PlanError):
    def __init__(self, *, line: int, finding_id: str, kind: FindingKind) -> None:
        self.line = line
        self.finding_id = finding_id
        self.kind = kind
        super().__init__(
            f'line {line}: {finding_id} is a {kind} finding, and a promise rests only on a '
            'decision or a known. Record what the owner decided or a scout verified, then '
            'name that.'
        )


class UnsetLightsError(PlanError):
    def __init__(self, *, status: str) -> None:
        self.status = status
        super().__init__(
            f'the plan is {status} and lights is not set. Ask the owner whether the lights are on'
            ' or off, and write their answer.'
        )


class MalformedIssueError(PlanError):
    def __init__(self, *, issue: str) -> None:
        self.issue = issue
        super().__init__(
            f'issue {issue!r} is not the link of a GitHub issue. Write the URL gh printed when the'
            ' issue was created, or null.'
        )


class StrayRiskError(PlanError):
    def __init__(self, *, line: int) -> None:
        self.line = line
        super().__init__(
            f'line {line}: this line under "## Risks" is neither a risk nor one of its parts. Write'
            ' a risk as "- R1: " and what could go wrong, with one "  - signal: ", one'
            ' "  - tasks: " and one "  - handling: " nested below it, and fold anything else into'
            ' those lines.'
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
