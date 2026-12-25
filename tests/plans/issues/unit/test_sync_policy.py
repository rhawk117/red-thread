"""SyncPolicy: the one gh command that brings an issue in step, and when there is none to run."""

import string
from dataclasses import dataclass
from itertools import batched, islice
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from red_thread_plans.issues.policy import SyncPolicy

from tests.params import as_params
from tests.plans.issues.builders import BODY_FILE, create_draft, create_tracked, name_issue

if TYPE_CHECKING:
    from red_thread_plans.issues.domain import IssueDraft, TrackedIssue

EPIC = name_issue(1)
FIRST = name_issue(2)
SECOND = name_issue(3)
FOREIGN = name_issue(40)
COMMAND_WORDS = 4


@dataclass(slots=True, kw_only=True, frozen=True)
class SyncGap:
    name: str
    draft: IssueDraft
    tracked: TrackedIssue
    flags: tuple[str, ...]
    marks: tuple[pytest.MarkDecorator, ...] = ()


@dataclass(slots=True, kw_only=True, frozen=True)
class SyncPair:
    draft: IssueDraft
    tracked: TrackedIssue
    siblings: frozenset[str]

    @property
    def command(self) -> tuple[str, ...]:
        edit = SyncPolicy(draft=self.draft, tracked=self.tracked, siblings=self.siblings).edit
        return () if edit is None else edit.command


def issue_sync_gap_cases() -> pytest.MarkDecorator:
    same = create_draft()
    gaps = (
        SyncGap(name='same', draft=same, tracked=create_tracked(), flags=()),
        SyncGap(
            name='title',
            draft=same,
            tracked=create_tracked(title='Cap the retries'),
            flags=('--title', same.title),
        ),
        SyncGap(
            name='body',
            draft=same,
            tracked=create_tracked(body='Stop every job.\n'),
            flags=('--body-file', str(BODY_FILE)),
        ),
        SyncGap(
            name='indent-in-the-body',
            draft=create_draft(body='1. Count.\n   Then stop.\n'),
            tracked=create_tracked(body='1. Count.\nThen stop.\n'),
            flags=('--body-file', str(BODY_FILE)),
        ),
        SyncGap(
            name='no-parent-yet',
            draft=create_draft(parent=EPIC),
            tracked=create_tracked(),
            flags=('--parent', EPIC),
        ),
        SyncGap(
            name='another-parent',
            draft=create_draft(parent=EPIC),
            tracked=create_tracked(parent=FOREIGN),
            flags=('--parent', EPIC),
        ),
        SyncGap(
            name='parent-the-owner-chose',
            draft=same,
            tracked=create_tracked(parent=FOREIGN),
            flags=(),
        ),
        SyncGap(
            name='new-dependencies',
            draft=create_draft(blocked_by=(SECOND, FIRST)),
            tracked=create_tracked(),
            flags=('--add-blocked-by', f'{FIRST},{SECOND}'),
        ),
        SyncGap(
            name='sibling-replaced',
            draft=create_draft(blocked_by=(SECOND,)),
            tracked=create_tracked(blocked_by=(FIRST,)),
            flags=('--add-blocked-by', SECOND, '--remove-blocked-by', FIRST),
        ),
        SyncGap(
            name='link-the-owner-added',
            draft=same,
            tracked=create_tracked(blocked_by=(FOREIGN,)),
            flags=(),
        ),
    )
    return pytest.mark.parametrize('gap', as_params(gaps))


def split_urls(value: str) -> frozenset[str]:
    return frozenset(filter(None, value.split(',')))


def run_edit(pair: SyncPair) -> SyncPair:
    held = dict(batched(islice(pair.command, COMMAND_WORDS, None), 2, strict=True))
    tracked = pair.tracked
    parent = None if tracked.parent is None else tracked.parent.url
    body = pair.draft.body if '--body-file' in held else tracked.body
    kept = tracked.blocked_by.urls - split_urls(held.get('--remove-blocked-by', ''))
    edited = create_tracked(
        title=held.get('--title', tracked.title),
        body=body,
        parent=held.get('--parent', parent),
        blocked_by=tuple(kept | split_urls(held.get('--add-blocked-by', ''))),
    )
    return SyncPair(draft=pair.draft, tracked=edited, siblings=pair.siblings)


class TestSyncPolicy:
    siblings = frozenset({FIRST, SECOND})
    urls = st.sampled_from((EPIC, FIRST, SECOND, FOREIGN))
    parents = st.none() | urls
    links = st.lists(urls, unique=True).map(tuple)
    drafts = st.builds(
        create_draft,
        title=st.text(),
        body=st.text(),
        url=st.just(EPIC),
        parent=parents,
        blocked_by=links,
    )
    open_issues = st.builds(
        create_tracked, title=st.text(), body=st.text(), parent=parents, blocked_by=links
    )
    closed_issues = st.builds(create_tracked, title=st.text(), state=st.just('CLOSED'))
    pairs = st.builds(SyncPair, draft=drafts, tracked=open_issues, siblings=st.frozensets(urls))
    bodies = st.lists(st.text(string.printable.replace('\r', ''))).map('\n'.join)
    blank_lines = st.lists(st.sampled_from(('\r\n', '\n', ' \r\n'))).map(''.join)

    def list_flags(self, draft: IssueDraft, tracked: TrackedIssue) -> tuple[str, ...]:
        pair = SyncPair(draft=draft, tracked=tracked, siblings=self.siblings)
        return tuple(islice(pair.command, COMMAND_WORDS, None))

    @issue_sync_gap_cases()
    def test_an_edit_names_only_what_differs(self, gap: SyncGap) -> None:
        assert self.list_flags(gap.draft, gap.tracked) == gap.flags

    @given(body=bodies, before=blank_lines, after=blank_lines)
    def test_line_endings_and_outer_blank_lines_are_no_difference(
        self, body: str, before: str, after: str
    ) -> None:
        stored = f'{before}{body.replace("\n", "\r\n")}{after}'

        assert self.list_flags(create_draft(body=body), create_tracked(body=stored)) == ()

    @given(pair=pairs)
    def test_running_the_edit_leaves_nothing_to_edit(self, pair: SyncPair) -> None:
        assert run_edit(pair).command == ()

    @given(pair=pairs)
    def test_a_link_to_an_issue_outside_the_epic_survives(self, pair: SyncPair) -> None:
        foreign = pair.tracked.blocked_by.urls - pair.siblings

        assert foreign <= run_edit(pair).tracked.blocked_by.urls

    @given(draft=drafts, tracked=closed_issues)
    def test_a_closed_issue_is_never_edited(self, draft: IssueDraft, tracked: TrackedIssue) -> None:
        assert SyncPolicy(draft=draft, tracked=tracked).report.steps == ()
