"""What a frontmatter field may hold, in a plan and an epic alike: title, branch and issue."""

import re

from red_thread_plans.errors import InvalidBranchError, InvalidTitleError, MalformedIssueError

ISSUE_URL = re.compile(r'https://[^\s/]+/[^\s/]+/[^\s/]+/issues/[1-9]\d*')
BRANCH_PART = r'(?!\.)[^\s/~^:?*\[\\\x00-\x1f\x7f]+(?<!\.lock)'
BRANCH = re.compile(rf'(?!-|HEAD\Z|.*(?:\.\.|@\{{)){BRANCH_PART}(?:/{BRANCH_PART})*(?<!\.)')
TITLE_LIMIT = 256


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
