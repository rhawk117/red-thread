"""The criteria and finding ids a plan is refused for: none, short, misspelled, unknown or unfit."""

from typing import TYPE_CHECKING

from red_thread_plans.errors.base import PlanError

if TYPE_CHECKING:
    from red_thread_casefile.domain import FindingKind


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


class ShorthandError(PlanError):
    def __init__(self, *, line: int, written: str) -> None:
        self.line = line
        self.written = written
        super().__init__(
            f'line {line}: {written} is shorthand, so check does not read every id it stands for.'
            ' Write each id in full and one by one, such as (C1.e1, C1.e2, C1.T1.e3), and use'
            ' another word for what is not a finding.'
        )


class MisspelledFindingIdError(PlanError):
    def __init__(self, *, line: int, written: str, finding_id: str) -> None:
        self.line = line
        self.written = written
        self.finding_id = finding_id
        super().__init__(
            f'line {line}: {written} is not how a finding id is spelled, so check does not read it.'
            f' Write {finding_id}.'
        )


class UnlistedCaseError(PlanError):
    def __init__(self, *, line: int, finding_id: str, alias: str) -> None:
        self.line = line
        self.finding_id = finding_id
        self.alias = alias
        super().__init__(
            f'line {line}: {finding_id} names case {alias}, which is not under cases in the'
            f' frontmatter. Add the case there as "{alias}: <case-id>", or correct the finding id.'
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
