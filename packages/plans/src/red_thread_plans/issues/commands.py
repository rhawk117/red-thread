"""The gh commands a step runs, written out for whoever has the owner's approval to run them."""

from typing import TYPE_CHECKING

from red_thread_plans.issues.domain import Step

if TYPE_CHECKING:
    from red_thread_plans.issues.domain import IssueDraft, PullRequest


def write_parent_flags(draft: IssueDraft) -> tuple[str, ...]:
    return () if draft.parent is None else ('--parent', draft.parent)


def write_creation(draft: IssueDraft) -> Step:
    blocked = ('--blocked-by', ','.join(draft.blocked_by)) if draft.blocked_by else ()
    return Step(
        purpose=(
            f'create the issue of {draft.label}, then write the URL it prints as issue in'
            f' {draft.record}'
        ),
        command=(
            *('gh', 'issue', 'create', '--title', draft.title),
            *('--body-file', str(draft.body_file)),
            *write_parent_flags(draft),
            *blocked,
        ),
    )


def write_drop(label: str, url: str, reason: str) -> Step:
    return Step(
        purpose=f'close the issue of {label}, which was dropped',
        command=('gh', 'issue', 'close', url, '--reason', 'not planned', '--comment', reason),
    )


def write_landing(label: str, url: str, merged: PullRequest) -> Step:
    comment = f'Merged in {merged.url}'
    return Step(
        purpose=f'close the issue of {label}, whose pull request merged',
        command=('gh', 'issue', 'close', url, '--reason', 'completed', '--comment', comment),
    )


def write_epic_close(label: str, url: str, *, is_landed: bool) -> Step:
    reason = 'completed' if is_landed else 'not planned'
    return Step(
        purpose=f'close the issue of {label}, whose tickets are all closed',
        command=('gh', 'issue', 'close', url, '--reason', reason),
    )
