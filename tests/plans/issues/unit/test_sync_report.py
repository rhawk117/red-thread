"""SyncPolicy.report: the notes beside an edit, or in its place when the issue has moved."""

from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_plans.issues.policy import SyncPolicy
from red_thread_plans.issues.signature import sign_body

from tests.plans.issues.builders import RECORD, create_draft, create_tracked, name_issue

if TYPE_CHECKING:
    from red_thread_plans.issues.domain import Report

ISSUE = name_issue(1)


class TestMovedIssue:
    old_urls = st.from_regex(
        r'https://github\.com/example/old-[a-z]{1,9}/issues/[1-9][0-9]{0,3}', fullmatch=True
    )

    def compare_moved(self, recorded: str) -> Report:
        draft = create_draft(
            title='Cap every job', url=recorded, parent=recorded, blocked_by=(recorded,)
        )
        tracked = create_tracked(parent=ISSUE, blocked_by=(ISSUE,))
        return SyncPolicy(draft=draft, tracked=tracked).report

    @pytest.mark.regression
    @given(recorded=old_urls)
    @example(recorded='https://github.com/example/old/issues/1')
    def test_an_issue_that_moved_is_named_and_not_edited(self, recorded: str) -> None:
        report = self.compare_moved(recorded)

        (note,) = report.notes
        assert (report.steps, report.waiting) == ((), ())
        assert ISSUE in note
        assert str(RECORD) in note


class TestOverwrittenBody:
    bodies = st.text().filter(str.strip)
    additions = st.text(st.characters(exclude_categories=('C', 'Z')), min_size=1)

    def replace_body(self, stored: str) -> Report:
        draft = create_draft(body=sign_body('Stop each failing job.'), url=ISSUE)
        return SyncPolicy(draft=draft, tracked=create_tracked(body=stored)).report

    @given(body=bodies)
    def test_a_body_publish_wrote_is_replaced_with_no_note(self, body: str) -> None:
        report = self.replace_body(sign_body(f'{body}\nCount it.').replace('\n', '\r\n'))

        assert (len(report.steps), report.notes) == (1, ())

    @given(body=bodies, added=additions)
    def test_a_body_edited_on_github_is_replaced_with_a_note(self, body: str, added: str) -> None:
        report = self.replace_body(f'{sign_body(body)}{added}')

        (note,) = report.notes
        assert len(report.steps) == 1
        assert f'someone edited the body of {ISSUE}' in note
