"""The failures of a whole case and of the commands that read it."""

from typing import TYPE_CHECKING

from red_thread_casefile.errors.base import CaseFileError

if TYPE_CHECKING:
    from pathlib import Path

    from red_thread_casefile.lenses import Lens


class CaseNotFoundError(CaseFileError):
    def __init__(self, *, path: Path) -> None:
        self.path = path
        super().__init__(
            f'{path} is not a case directory, because it has no case.md. '
            'Pass the directory that init printed.'
        )


class MisplacedCaseError(CaseFileError):
    def __init__(self, *, path: Path) -> None:
        self.path = path
        super().__init__(
            f'{path} is not in a .red-thread directory, so nothing says which repository it '
            'belongs to. Pass the directory that init printed.'
        )


class CaseExistsError(CaseFileError):
    def __init__(self, *, case_id: str) -> None:
        self.case_id = case_id
        super().__init__(
            f'the case {case_id} already exists. Write to its case.md, or pass --slug to open '
            'a new one.'
        )


class UnnameableCaseError(CaseFileError):
    def __init__(self, *, label: str) -> None:
        self.label = label
        super().__init__(
            f'no id can be made from {label!r}, because it has no letter from a to z and no digit. '
            'Pass --slug with one to five words written in those.'
        )


class MalformedSelectionError(CaseFileError):
    def __init__(self, *, reason: str) -> None:
        self.reason = reason
        super().__init__(
            f'the selection cannot be read: {reason}. Send one JSON object with any of the keys '
            'title, goal, include, blocking and omit, or send nothing.'
        )


class UnknownSelectedFindingError(CaseFileError):
    def __init__(self, *, finding_id: str) -> None:
        self.finding_id = finding_id
        super().__init__(
            f'the selection names {finding_id}, which is not a live finding. '
            'Run render --full and use the finding ids it shows.'
        )


class UnshownSelectedFindingError(CaseFileError):
    def __init__(self, *, finding_id: str, kind: str, lens: str) -> None:
        self.finding_id = finding_id
        self.kind = kind
        self.lens = lens
        super().__init__(
            f'the selection names {finding_id}, and the {lens} has no section for a finding of '
            f'kind {kind}. Leave it out of the selection, or export a lens that shows that kind.'
        )


class UnomittableFindingError(CaseFileError):
    def __init__(self, *, finding_id: str) -> None:
        self.finding_id = finding_id
        super().__init__(
            f'omit in the selection names {finding_id}, which is not a live decision of this case. '
            'omit is for decisions to leave out, such as one that only steered the investigation. '
            'To leave out another finding, list the ones to show in include.'
        )


class LensOverBudgetError(CaseFileError):
    def __init__(self, *, lens: Lens, lines: int, decisions: int) -> None:
        self.lens = lens.name
        self.lines = lines
        self.budget = lens.budget
        self.decisions = decisions
        advice = 'Send a selection whose include lists fewer findings, most important first.'
        if decisions:
            advice = (
                f'{advice} Decisions shown: {decisions}. include leaves out none of them: put the '
                'ids of those that only steered the investigation in omit.'
            )
        super().__init__(
            f'the {lens.name} came to {lines} lines and its budget is {lens.budget}, so nothing '
            f'was written. {advice}'
        )


class InvalidPageUrlError(CaseFileError):
    def __init__(self, *, url: str) -> None:
        self.url = url
        super().__init__(
            f'case.md: page_url {url!r} is not an https link. Write the link that publishing '
            'the board returned.'
        )


class SecretInCaseError(CaseFileError):
    def __init__(self, *, field: str, scrubbed: str, is_in_id: bool = False) -> None:
        self.field = field
        self.scrubbed = scrubbed
        self.is_in_id = is_in_id
        places = 'target, and the # title line that repeats it,' if field == 'target' else field
        renaming = (
            'The case id holds it too: rename the case directory and write the new name in id. '
        )
        super().__init__(
            f'case.md: {places} holds what looks like a secret. {renaming if is_in_id else ""}'
            f'Replace the value with: {scrubbed}'
        )


class UnreadableInputError(CaseFileError):
    def __init__(self, *, path: str | None, reason: str) -> None:
        self.path = path
        self.reason = reason
        super().__init__(
            f'{path or "standard input"} cannot be read ({reason}). Pass a file of UTF-8 text that '
            'exists, or leave the option out and send the text on standard input.'
        )
