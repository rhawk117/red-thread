"""SyncPolicy.report: the notes beside an edit, or in its place when the issue has moved."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_plans.issues.policy import SyncPolicy
from red_thread_plans.issues.signature import sign_body

from tests.params import as_labelled_params, as_params
from tests.plans.issues.builders import RECORD, create_draft, create_tracked, name_issue

if TYPE_CHECKING:
    from red_thread_plans.issues.domain import IssueDraft, Report, TrackedIssue

ISSUE = name_issue(1)
OTHER = name_issue(2)
REPLACED = 'Until this edit, GitHub says'


@dataclass(slots=True, kw_only=True, frozen=True)
class ReplacedValue:
    name: str
    tracked: TrackedIssue
    said: str
    draft: IssueDraft = field(default_factory=create_draft)
    marks: tuple[pytest.MarkDecorator, ...] = ()


def replaced_value_cases() -> pytest.MarkDecorator:
    values = (
        ReplacedValue(
            name='title',
            tracked=create_tracked(title='Cap the retries'),
            said="its title is 'Cap the retries'",
        ),
        ReplacedValue(
            name='parent',
            draft=create_draft(parent=ISSUE),
            tracked=create_tracked(parent=OTHER),
            said=f'its parent is {OTHER}',
        ),
        ReplacedValue(
            name='dependency',
            tracked=create_tracked(blocked_by=(OTHER,)),
            said=f'it is blocked by {OTHER}',
        ),
        ReplacedValue(
            name='title-and-dependency',
            tracked=create_tracked(title='Cap them', blocked_by=(OTHER,)),
            said=f"its title is 'Cap them' and it is blocked by {OTHER}",
        ),
    )
    return pytest.mark.parametrize('replaced', as_params(values))


def added_value_cases() -> pytest.MarkDecorator:
    drafts = {
        'body': create_draft(body='Stop every job.\n'),
        'first-parent': create_draft(parent=ISSUE),
        'new-dependency': create_draft(blocked_by=(OTHER,)),
    }
    return pytest.mark.parametrize('draft', as_labelled_params(drafts))


class TestReplacedValues:
    siblings = frozenset({OTHER})

    def write_purpose(self, draft: IssueDraft, tracked: TrackedIssue) -> str:
        edit = SyncPolicy(draft=draft, tracked=tracked, siblings=self.siblings).edit
        assert edit is not None
        return edit.purpose

    @replaced_value_cases()
    def test_an_edit_says_what_it_replaces_on_github(self, replaced: ReplacedValue) -> None:
        purpose = self.write_purpose(replaced.draft, replaced.tracked)

        assert purpose.endswith(f'{REPLACED} {replaced.said}')

    @added_value_cases()
    def test_an_edit_that_only_adds_says_nothing_of_the_kind(self, draft: IssueDraft) -> None:
        assert REPLACED not in self.write_purpose(draft, create_tracked())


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
