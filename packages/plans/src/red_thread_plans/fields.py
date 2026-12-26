"""What a frontmatter field may hold, in a plan and an epic alike: id, title, branch and issue."""

import re

from red_thread_plans.errors import (
    InvalidBranchError,
    InvalidHomeError,
    InvalidTitleError,
    MalformedIssueError,
    MismatchedIdError,
)

ISSUE_URL = re.compile(r'(?P<home>https://[^\s/]+/[^\s/]+/[^\s/]+/issues)/(?P<number>[1-9]\d*)')
RECORD_ID = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
BRANCH_PART = r'(?!\.)[\w.+@#=-]+(?<!\.lock)'
BRANCH = re.compile(rf'(?!-|(?:HEAD|@)\Z|.*\.\.){BRANCH_PART}(?:/{BRANCH_PART})*(?<!\.)')
TITLE_LIMIT = 256


def get_id_problem(
    record_id: str, home: str, *, names_branch: bool = False
) -> InvalidHomeError | MismatchedIdError | None:
    if not RECORD_ID.fullmatch(home):
        return InvalidHomeError(home=home)

    if record_id != home:
        return MismatchedIdError(record_id=record_id, home=home, names_branch=names_branch)

    return None


def describe_title_fault(title: str) -> str | None:
    if not title.strip():
        return 'is blank'

    if title.splitlines() != [title]:
        return 'holds a line break'

    if len(title) > TITLE_LIMIT:
        return f'is over the {TITLE_LIMIT} characters GitHub allows'

    return None


def get_title_problem(title: str) -> InvalidTitleError | None:
    reason = describe_title_fault(title)
    return None if reason is None else InvalidTitleError(title=title, reason=reason)


def get_branch_problem(field: str, branch: str) -> InvalidBranchError | None:
    if BRANCH.fullmatch(branch):
        return None
    return InvalidBranchError(field=field, branch=branch)


def get_issue_problem(issue: str | None) -> MalformedIssueError | None:
    if issue is None or ISSUE_URL.fullmatch(issue):
        return None
    return MalformedIssueError(issue=issue)
