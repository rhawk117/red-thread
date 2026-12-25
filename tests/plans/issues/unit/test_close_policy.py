"""ClosePolicy: an issue closes on the pull request that landed it, and the plan is then marked."""

from dataclasses import replace

import pytest
from red_thread_plans.issues.landing import ClosePolicy, LandingPolicy

from tests.plans.issues.builders import create_pull, create_tracked, name_issue, name_pull

LABEL = 'ticket cap-attempts'
RECORD = '.red-thread/tickets/20261126-cap-retries/plan.md'
BRANCH = 'cap-attempts'


class TestClosePolicy:
    @pytest.fixture
    def landed(self) -> ClosePolicy:
        pulls = {BRANCH: (create_pull('main', number=10), create_pull('main', number=9))}
        return ClosePolicy(
            label=LABEL,
            record=RECORD,
            branch=BRANCH,
            tracked=create_tracked(number=3),
            landing=LandingPolicy(pulls=pulls, target='main'),
        )

    @pytest.fixture
    def stranded(self) -> ClosePolicy:
        return ClosePolicy(
            label=LABEL,
            record=RECORD,
            branch=BRANCH,
            tracked=create_tracked(number=3),
            landing=LandingPolicy(pulls={BRANCH: (create_pull('count-attempts'),)}, target='main'),
        )

    @pytest.fixture
    def claimed_done(self, stranded: ClosePolicy) -> ClosePolicy:
        return replace(stranded, is_done=True)

    @pytest.fixture
    def closed_unmerged(self) -> ClosePolicy:
        return ClosePolicy(
            label=LABEL,
            record=RECORD,
            branch=BRANCH,
            tracked=create_tracked(number=3, state='CLOSED'),
            landing=LandingPolicy(target='main'),
        )

    def test_a_landed_issue_is_closed_as_completed_in_its_pull_request(
        self, landed: ClosePolicy
    ) -> None:
        (step,) = landed.report.steps

        assert step.command == (
            *('gh', 'issue', 'close', name_issue(3)),
            *('--reason', 'completed', '--comment', f'Merged in {name_pull(10)}'),
        )

    def test_a_landed_plan_is_asked_to_be_marked_done(self, landed: ClosePolicy) -> None:
        (note,) = landed.report.notes

        assert 'status: done' in note
        assert RECORD in note

    def test_a_merge_that_has_not_reached_the_base_waits(self, stranded: ClosePolicy) -> None:
        (reason,) = stranded.report.waiting

        assert stranded.report.steps == ()
        assert reason.startswith(LABEL)
        assert 'has not reached main' in reason
        assert RECORD not in reason

    def test_a_done_plan_that_has_not_landed_waits_with_what_it_claims(
        self, claimed_done: ClosePolicy
    ) -> None:
        (reason,) = claimed_done.report.waiting

        assert (claimed_done.report.steps, claimed_done.report.notes) == ((), ())
        assert 'has not reached main' in reason
        assert f'{RECORD} says done and {name_issue(3)} is open' in reason

    def test_an_issue_closed_without_a_merge_is_a_question_for_the_owner(
        self, closed_unmerged: ClosePolicy
    ) -> None:
        (note,) = closed_unmerged.report.notes

        assert name_issue(3) in note
        assert BRANCH in note
        assert 'finished or dropped' in note
