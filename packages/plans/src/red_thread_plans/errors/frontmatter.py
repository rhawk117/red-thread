"""The keys of a plan's frontmatter that cannot be read or hold a value nothing could use."""

from red_thread_plans.errors.base import PlanError

FIELDS = 'id, title, status, revision, created, head, cases, lights, branch, epic and issue'
QUOTING = (
    'Quote a value that holds ": " or " #", or that starts with a quote mark, a bracket or "*"'
)


class PlanShapeError(PlanError):
    def __init__(self, *, reason: str, hint: str | None = None) -> None:
        self.reason = reason
        self.hint = hint
        fix = hint or f'Keep the frontmatter that init wrote: the keys {FIELDS}. {QUOTING}'
        super().__init__(f'the plan cannot be read: {reason}. {fix}.')


class MismatchedIdError(PlanError):
    def __init__(self, *, record_id: str, home: str, names_branch: bool = False) -> None:
        self.record_id = record_id
        self.home = home
        self.names_branch = names_branch
        renamed = (
            ' If the directory was renamed, give it its old name back, or write branch:'
            f' {record_id!r} as well, because the work is on the branch named after the old id.'
        )
        advice = renamed if names_branch else ''
        super().__init__(
            f'id {record_id!r} is not the name of the directory this file is in. If this file is a'
            f' copy, delete it and run init instead. If it is not, write id: {home}.{advice}'
        )


class InvalidHomeError(PlanError):
    def __init__(self, *, home: str) -> None:
        self.home = home
        super().__init__(
            f'the directory {home!r} is not named the way init names one. Rename it to lowercase'
            ' words joined by hyphens, such as 20261126-cap-retries, and write that name as id.'
        )


class NoCasesError(PlanError):
    def __init__(self) -> None:
        super().__init__(
            'no case is named. Pass --case once for each case under .red-thread/ the work rests on.'
        )


class EmptyCasesError(PlanError):
    def __init__(self) -> None:
        super().__init__(
            'cases in the frontmatter is empty. Write each case the plan rests on below it, as'
            ' "  C1: <case-id>".'
        )


class MalformedAliasError(PlanError):
    def __init__(self, *, alias: str, case_id: str) -> None:
        self.alias = alias
        self.case_id = case_id
        super().__init__(
            f'{alias!r} under cases in the frontmatter is not an alias. Write C and a number that'
            f' does not start with 0, such as "C1: {case_id}".'
        )


class UntitledError(PlanError):
    def __init__(self, *, taken: str) -> None:
        self.taken = taken
        super().__init__(
            f'--title has no text, so {taken!r} was read as the title. Write one line that says'
            ' what the work delivers right after --title, in quotes.'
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
        unset = ' Or write null for a branch named after the id.' if field == 'branch' else ''
        super().__init__(
            f'{field} {branch!r} is not a branch name both git and a shell take as it stands. Write'
            ' one from letters, digits and . _ / + @ # = -, with no "-" or "/" in front, no "/" or'
            ' "." at the end, no ".." or "//", and no part that starts with "." or ends with'
            f' ".lock". HEAD or @ alone is not a name either.{unset}'
        )


class MalformedIssueError(PlanError):
    def __init__(self, *, issue: str) -> None:
        self.issue = issue
        super().__init__(
            f'issue {issue!r} is not the link of a GitHub issue. Write the URL gh printed when the'
            ' issue was created, or null.'
        )


class UnsetLightsError(PlanError):
    def __init__(self, *, status: str) -> None:
        self.status = status
        super().__init__(
            f'the plan is {status} and lights is not set. Ask the owner whether the lights are on'
            ' or off, and write their answer.'
        )
