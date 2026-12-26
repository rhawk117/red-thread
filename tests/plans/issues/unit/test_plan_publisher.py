"""PlanPublisher.publish: the one command that brings a plan's issue in step, or none."""

from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_plans.issues.errors import (
    GhFailedError,
    IssueOverBudgetError,
    IssueTooLongError,
    SecretInIssueError,
    TagInIssueError,
)

from tests.casefile.ledger.builders import QUEUE_LINES, QUEUE_PATH
from tests.params import as_params
from tests.plans.document.builders import PLAN_ID, SOUND_SECTIONS, TITLE
from tests.plans.issues.builders import create_tracked
from tests.plans.issues.unit.harness import (
    ACCEPTED,
    DONE,
    ISSUE,
    PLAN_PATH,
    PUBLISHED,
    create_publisher_harness,
)
from tests.plans.issues.unit.refusals import Refusal, plan_standing_refusal_cases

if TYPE_CHECKING:
    from red_thread_plans.issues.domain import Report

    from tests.plans.issues.unit.harness import PublisherHarness

APPROACH = SOUND_SECTIONS['Approach']


def issue_body_refusal_cases() -> pytest.MarkDecorator:
    secret = Refusal(
        name='secret',
        edits=(*ACCEPTED, (APPROACH, 'Sign in with password = hunter2hunter2')),
        problem=SecretInIssueError,
        mentions=PLAN_ID,
    )
    long = Refusal(
        name='over-budget',
        edits=(*ACCEPTED, (APPROACH, 'Count the attempts.\n' * 200)),
        problem=IssueOverBudgetError,
        mentions=PLAN_ID,
    )
    logged = Refusal(
        name='one-long-line',
        edits=(*ACCEPTED, (APPROACH, 'x' * 70_000)),
        problem=IssueTooLongError,
        mentions=PLAN_ID,
    )
    tagged = Refusal(
        name='tag-outside-code',
        edits=(*ACCEPTED, (APPROACH, 'Keep the <details> fold closed.')),
        problem=TagInIssueError,
        mentions='<details>',
    )
    return pytest.mark.parametrize('refusal', as_params((secret, long, logged, tagged)))


class TestCheckPlan:
    @pytest.fixture
    def finished(self) -> PublisherHarness:
        secret = (APPROACH, 'Sign in with password = hunter2hunter2')
        return create_publisher_harness(*ACCEPTED, DONE, secret)

    @issue_body_refusal_cases()
    def test_a_body_publish_would_refuse_is_refused_at_check(
        self, refused: PublisherHarness, refusal: Refusal
    ) -> None:
        with pytest.raises(refusal.problem, match=refusal.mentions):
            refused.publisher.check()

    def test_a_check_counts_the_grounds_and_writes_no_body(
        self, accepted: PublisherHarness
    ) -> None:
        checked = accepted.publisher.check()

        assert (checked.criteria, checked.findings) == (1, 2)
        assert (accepted.tracker.asked, accepted.bodies.files) == ([], {})

    def test_a_done_plan_is_not_sent_so_its_body_is_not_judged(
        self, finished: PublisherHarness
    ) -> None:
        assert finished.publisher.check() == finished.publisher.planner.check()


class TestRefusePublish:
    @pytest.fixture
    def unknown(self, accepted: PublisherHarness) -> PublisherHarness:
        accepted.edit(PUBLISHED)
        return accepted

    def assert_refused_untouched(self, harness: PublisherHarness, refusal: Refusal) -> None:
        with pytest.raises(refusal.problem, match=refusal.mentions):
            harness.publisher.publish()
        assert harness.tracker.asked == []
        assert harness.bodies.files == {}

    @plan_standing_refusal_cases()
    def test_a_plan_not_fit_to_publish_is_refused(
        self, refused: PublisherHarness, refusal: Refusal
    ) -> None:
        self.assert_refused_untouched(refused, refusal)

    @issue_body_refusal_cases()
    def test_a_body_not_fit_to_send_is_never_written(
        self, refused: PublisherHarness, refusal: Refusal
    ) -> None:
        self.assert_refused_untouched(refused, refusal)

    def test_an_issue_github_does_not_know_is_an_error(self, unknown: PublisherHarness) -> None:
        with pytest.raises(GhFailedError, match=ISSUE):
            unknown.publisher.publish()


class TestPublishPlan:
    @pytest.fixture
    def finished(self, published: PublisherHarness) -> PublisherHarness:
        published.edit(DONE)
        published.bodies.files.clear()
        return published

    def test_a_plan_with_no_issue_gets_one_created_from_the_saved_body(
        self, accepted: PublisherHarness
    ) -> None:
        (step,) = accepted.publisher.publish().steps

        body_file = str(accepted.bodies.root.joinpath('issue.md'))
        assert step.command == (
            *('gh', 'issue', 'create', '--title', TITLE),
            *('--body-file', body_file),
        )
        assert str(PLAN_PATH) in step.purpose
        assert SOUND_SECTIONS['Intent'] in accepted.body

    def test_an_issue_just_created_is_in_step(self, published: PublisherHarness) -> None:
        report = published.publisher.publish()

        assert (report.steps, report.waiting, report.notes) == ((), (), ())
        assert published.tracker.asked == [ISSUE]

    def test_a_done_plan_is_left_alone(self, finished: PublisherHarness) -> None:
        report = finished.publisher.publish()

        assert (report.steps, len(report.notes)) == ((), 1)
        assert finished.tracker.asked == []
        assert finished.bodies.files == {}


class TestPublishAfterACaseChange:
    @pytest.fixture
    def unsettled(self, published: PublisherHarness) -> PublisherHarness:
        published.replace_ground_of_first_finding()
        return published

    def test_a_finding_whose_ground_was_replaced_edits_the_body(
        self, unsettled: PublisherHarness
    ) -> None:
        report = unsettled.publisher.publish()

        assert len(report.steps) == 1
        assert unsettled.publisher.desk.wording.rests_on_retired in unsettled.body


class TestPublishChange:
    new_title = 'Cap the attempts of every job'
    sources = st.lists(st.sampled_from(QUEUE_LINES) | st.text()).map(tuple)

    @pytest.fixture
    def renamed(self, published: PublisherHarness) -> PublisherHarness:
        published.edit((f'title: {TITLE}', f'title: {self.new_title}'))
        return published

    @pytest.fixture
    def revised(self, published: PublisherHarness) -> PublisherHarness:
        published.edit(('revision: 1', 'revision: 2'))
        return published

    @pytest.fixture
    def edited_on_github(self, revised: PublisherHarness) -> PublisherHarness:
        revised.track(create_tracked(title=TITLE, body=f'Ask me first.\r\n{revised.body}'))
        return revised

    @pytest.fixture
    def closed_early(self, revised: PublisherHarness) -> PublisherHarness:
        revised.track(create_tracked(state='CLOSED'))
        return revised

    def publish_over(self, source: tuple[str, ...]) -> Report:
        harness = create_publisher_harness(*ACCEPTED)
        harness.publish_first_issue()
        harness.tree.write(QUEUE_PATH, source)
        return harness.publisher.publish()

    def test_a_new_title_is_the_only_edit(self, renamed: PublisherHarness) -> None:
        (step,) = renamed.publisher.publish().steps

        assert step.command == ('gh', 'issue', 'edit', ISSUE, '--title', self.new_title)

    def test_a_new_revision_edits_the_body(self, revised: PublisherHarness) -> None:
        report = revised.publisher.publish()

        (step,) = report.steps
        body_file = str(revised.bodies.root.joinpath('issue.md'))
        assert step.command == ('gh', 'issue', 'edit', ISSUE, '--body-file', body_file)
        assert 'revision 2' in revised.body
        assert report.notes == ()

    def test_an_edit_made_on_github_is_noted_before_it_is_replaced(
        self, edited_on_github: PublisherHarness
    ) -> None:
        report = edited_on_github.publisher.publish()

        (note,) = report.notes
        assert len(report.steps) == 1
        assert ISSUE in note

    @pytest.mark.regression
    @pytest.mark.usefixtures('warm_publisher')
    @given(source=sources)
    @example(source=('import os', *QUEUE_LINES))
    @example(source=('import time', 'def retry(job):', '    job.wait()', '    return job.run()'))
    def test_a_cited_file_edited_since_leaves_the_issue_in_step(
        self, source: tuple[str, ...]
    ) -> None:
        report = self.publish_over(source)

        assert (report.steps, report.waiting, report.notes) == ((), (), ())

    def test_an_issue_closed_early_is_reported_and_not_edited(
        self, closed_early: PublisherHarness
    ) -> None:
        report = closed_early.publisher.publish()

        assert report.steps == ()
        assert ISSUE in ' '.join(report.notes)
