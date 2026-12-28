"""Issues, pull requests and drafts the publishing tests share."""

from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from red_thread_plans.issues.domain import (
    IssueDraft,
    IssueLink,
    IssueLinks,
    MergeCommit,
    PullRequest,
    TrackedIssue,
)

if TYPE_CHECKING:
    from red_thread_plans.issues.domain import IssueState, PullCommit, PullState

REPOSITORY = 'https://github.com/example/project'
BODY_FILE = Path('out/issue.md')
RECORD = Path('plan.md')
MERGED_AT = datetime(2026, 12, 1, 10, tzinfo=UTC)


def name_issue(number: int) -> str:
    return f'{REPOSITORY}/issues/{number}'


def name_pull(number: int) -> str:
    return f'{REPOSITORY}/pull/{number}'


def write_sample(line: str) -> str:
    return f'Count it.\n\n```python\n{line}\n```\n'


def create_draft(
    *,
    title: str = 'Cap the attempts',
    body: str = 'Stop a failing job.\n',
    url: str | None = None,
    parent: str | None = None,
    blocked_by: tuple[str, ...] = (),
) -> IssueDraft:
    return IssueDraft(
        label='ticket cap-attempts',
        title=title,
        body=body,
        body_file=BODY_FILE,
        record=RECORD,
        url=url,
        parent=parent,
        blocked_by=blocked_by,
    )


def create_tracked(
    *,
    number: int = 1,
    title: str = 'Cap the attempts',
    body: str = 'Stop a failing job.\n',
    state: IssueState = 'OPEN',
    parent: str | None = None,
    blocked_by: tuple[str, ...] = (),
) -> TrackedIssue:
    above = None if parent is None else IssueLink(url=parent)
    return TrackedIssue(
        url=name_issue(number),
        title=title,
        body=body,
        state=state,
        parent=above,
        blocked_by=IssueLinks(nodes=tuple(IssueLink(url=url) for url in blocked_by)),
    )


def create_pull(
    base: str,
    *,
    number: int = 10,
    state: PullState = 'MERGED',
    merged_at: datetime | None = MERGED_AT,
    is_cross_repository: bool = False,
    created_at: datetime | None = None,
    closed_at: datetime | None = None,
    merge: str | None = None,
    is_draft: bool = False,
    commits: tuple[PullCommit, ...] = (),
) -> PullRequest:
    return PullRequest(
        url=name_pull(number),
        state=state,
        base_ref_name=base,
        merged_at=merged_at,
        is_cross_repository=is_cross_repository,
        created_at=created_at,
        closed_at=closed_at,
        merge_commit=None if merge is None else MergeCommit(oid=merge),
        is_draft=is_draft,
        commits=commits,
    )
