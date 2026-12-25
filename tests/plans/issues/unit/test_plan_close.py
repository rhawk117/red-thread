"""PlanPublisher.close: an issue closes once its branch merged, and until then it waits or asks."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.issues.errors import UnpublishedError

from tests.params import as_params
from tests.plans.document.builders import PLAN_ID
from tests.plans.issues.builders import create_pull, create_tracked, name_pull
from tests.plans.issues.unit.harness import DONE, ISSUE
from tests.plans.issues.unit.refusals import plan_standing_refusal_cases

if TYPE_CHECKING:
    from red_thread_plans.issues.domain import IssueState

    from tests.plans.issues.unit.harness import Edit, PublisherHarness
    from tests.plans.issues.unit.refusals import Refusal

BRANCH = 'fix/cap-retries'


@dataclass(slots=True, kw_only=True, frozen=True)
class CloseState:
    name: str
    issue: IssueState
    merged: bool
    edits: tuple[Edit, ...] = ()
    closes: bool = False
    waits: bool = False
    notes: bool = False
    marks: tuple[pytest.MarkDecorator, ...] = ()


def plan_close_state_cases() -> pytest.MarkDecorator:
    done = (DONE,)
    states = (
        CloseState(name='merged-and-open', issue='OPEN', merged=True, closes=True, notes=True),
        CloseState(name='merged-and-closed', issue='CLOSED', merged=True, notes=True),
        CloseState(name='done-and-open', issue='OPEN', merged=True, edits=done, closes=True),
        CloseState(name='done-and-closed', issue='CLOSED', merged=True, edits=done),
        CloseState(name='unmerged-and-open', issue='OPEN', merged=False, waits=True),
        CloseState(name='unmerged-and-closed', issue='CLOSED', merged=False, notes=True),
        CloseState(
            name='done-unmerged-and-open', issue='OPEN', merged=False, edits=done, waits=True
        ),
        CloseState(name='done-unmerged-and-closed', issue='CLOSED', merged=False, edits=done),
    )
    return pytest.mark.parametrize('state', as_params(states))


class TestClosePlan:
    @pytest.fixture
    def closing(self, published: PublisherHarness, state: CloseState) -> PublisherHarness:
        opened = create_pull('main', state='OPEN', merged_at=None)
        pull = create_pull('main') if state.merged else opened
        published.track(create_tracked(state=state.issue))
        published.offer(PLAN_ID, pull)
        published.edit(*state.edits)
        return published

    @pytest.fixture
    def branched(self, published: PublisherHarness) -> PublisherHarness:
        published.edit(('branch: null', f'branch: {BRANCH}'))
        published.offer(PLAN_ID, create_pull('main', number=20))
        published.offer(BRANCH, create_pull('main', number=21))
        return published

    @pytest.fixture
    def done_without_issue(self, accepted: PublisherHarness) -> PublisherHarness:
        accepted.edit(DONE)
        return accepted

    @plan_standing_refusal_cases()
    def test_a_plan_not_fit_to_close_is_refused(
        self, refused: PublisherHarness, refusal: Refusal
    ) -> None:
        with pytest.raises(refusal.problem, match=refusal.mentions):
            refused.publisher.close()

    def test_a_plan_with_no_issue_has_nothing_to_close(self, accepted: PublisherHarness) -> None:
        with pytest.raises(UnpublishedError, match=PLAN_ID):
            accepted.publisher.close()

    @pytest.mark.regression
    def test_a_done_plan_with_no_issue_is_told_that_nothing_is_left(
        self, done_without_issue: PublisherHarness
    ) -> None:
        report = done_without_issue.publisher.close()

        (note,) = report.notes
        assert (report.steps, report.waiting) == ((), ())
        assert f'plan {PLAN_ID} is done' in note
        assert 'nothing to close' in note

    @plan_close_state_cases()
    def test_each_state_closes_waits_or_asks(
        self, closing: PublisherHarness, state: CloseState
    ) -> None:
        report = closing.publisher.close()

        found = (bool(report.steps), bool(report.waiting), bool(report.notes))
        assert found == (state.closes, state.waits, state.notes)

    def test_the_pull_request_of_the_named_branch_closes_the_issue(
        self, branched: PublisherHarness
    ) -> None:
        (step,) = branched.publisher.close().steps

        assert step.command[:4] == ('gh', 'issue', 'close', ISSUE)
        assert name_pull(21) in ' '.join(step.command)
