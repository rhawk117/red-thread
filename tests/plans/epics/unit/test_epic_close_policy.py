"""EpicClosePolicy: which tickets have landed, and that the epic closes only after all of them."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.epics.closing import EpicClosePolicy
from red_thread_plans.issues.domain import Report
from red_thread_plans.issues.landing import LandingPolicy

from tests.params import as_params
from tests.plans.epics.builders import BASE, create_fields
from tests.plans.epics.memory import EPIC_PATH, EpicState, create_ticket_plan, name_plan, open_epic
from tests.plans.issues.builders import create_pull, create_tracked, name_issue, name_pull

if TYPE_CHECKING:
    from red_thread_plans.domain import Status
    from red_thread_plans.issues.domain import IssueState, PullRequest

SLUG = 'cap-attempts'
OLD = 'old-attempts'
EPIC_ISSUE = name_issue(1)
TICKET_ISSUE = name_issue(2)
MERGED = create_pull(BASE)
UNMERGED = create_pull(BASE, state='OPEN', merged_at=None)


@dataclass(slots=True, kw_only=True, frozen=True)
class CloseCase:
    name: str
    status: Status = 'accepted'
    state: IssueState | None = 'CLOSED'
    pulls: tuple[PullRequest, ...] = (MERGED,)
    epic_status: Status = 'accepted'
    epic_state: IssueState = 'OPEN'
    dropped_state: IssueState | None = None
    has_open_drops: bool = False
    marks: tuple[pytest.MarkDecorator, ...] = ()


def epic_settled_cases() -> pytest.MarkDecorator:
    cases = (
        CloseCase(name='merged-and-closed'),
        CloseCase(name='merged-closed-and-done', status='done'),
        CloseCase(name='done-and-closed-with-no-pull-request', status='done', pulls=()),
        CloseCase(name='done-with-no-issue', status='done', state=None),
        CloseCase(name='dropped-ticket-closed', dropped_state='CLOSED'),
    )
    return pytest.mark.parametrize('case', as_params(cases))


def epic_unsettled_cases() -> pytest.MarkDecorator:
    cases = (
        CloseCase(name='merged-with-its-issue-open', state='OPEN'),
        CloseCase(name='done-with-its-issue-open', status='done', state='OPEN'),
        CloseCase(name='closed-with-no-pull-request', pulls=()),
        CloseCase(name='closed-with-its-pull-request-open', pulls=(UNMERGED,)),
        CloseCase(name='merged-into-another-branch', pulls=(create_pull('develop'),)),
        CloseCase(name='no-issue-yet', state=None),
        CloseCase(name='dropped-with-its-issue-open', dropped_state='OPEN', has_open_drops=True),
    )
    return pytest.mark.parametrize('case', as_params(cases))


def create_policy(case: CloseCase) -> EpicClosePolicy:
    state = EpicState(
        tickets={
            SLUG: create_fields(plan=SLUG),
            OLD: create_fields(plan=OLD, dropped='not needed'),
        },
        plans=(create_ticket_plan(SLUG, status=case.status), create_ticket_plan(OLD)),
        status=case.epic_status,
    )
    states = {SLUG: (2, case.state), OLD: (3, case.dropped_state)}
    return EpicClosePolicy(
        epic=open_epic(state).planner.load(),
        record=str(EPIC_PATH),
        own=create_tracked(number=1, state=case.epic_state),
        tracked={
            slug: create_tracked(number=number, state=held)
            for slug, (number, held) in states.items()
            if held is not None
        },
        landing=LandingPolicy(pulls={SLUG: case.pulls}, target=BASE),
        has_open_drops=case.has_open_drops,
    )


def list_closed(report: Report) -> list[str]:
    return [step.command[3] for step in report.steps]


class TestEpicReport:
    finished = CloseCase(name='finished', epic_status='done', epic_state='CLOSED')

    @epic_settled_cases()
    def test_the_epic_closes_once_every_live_ticket_is_settled(self, case: CloseCase) -> None:
        report = create_policy(case).report_epic()

        assert list_closed(report) == [EPIC_ISSUE]
        assert [str(EPIC_PATH) in note for note in report.notes] == [True]
        assert report.waiting == ()

    @epic_unsettled_cases()
    def test_the_epic_waits_for_a_ticket_that_is_not_settled(self, case: CloseCase) -> None:
        report = create_policy(case).report_epic()

        assert (report.steps, report.notes) == ((), ())
        assert len(report.waiting) == 1

    def test_a_done_epic_with_a_closed_issue_needs_nothing(self) -> None:
        assert create_policy(self.finished).report_epic() == Report()


class TestTicketReport:
    landed = CloseCase(name='landed', state='OPEN')
    pending = CloseCase(name='pending', state='OPEN', pulls=(UNMERGED,))
    unpublished = CloseCase(name='unpublished', state=None)
    abandoned = CloseCase(name='abandoned', pulls=())
    recorded = CloseCase(name='recorded', status='done')

    def report_ticket(self, case: CloseCase) -> Report:
        policy = create_policy(case)
        return policy.report_ticket(policy.epic.document.live[0])

    def test_a_landed_ticket_is_closed_and_its_plan_is_to_be_marked_done(self) -> None:
        report = self.report_ticket(self.landed)

        assert list_closed(report) == [TICKET_ISSUE]
        assert [str(name_plan(SLUG)) in note for note in report.notes] == [True]

    def test_an_open_pull_request_is_named(self) -> None:
        report = self.report_ticket(self.pending)

        assert report.steps == ()
        assert [name_pull(10) in line for line in report.waiting] == [True]

    def test_a_ticket_with_no_issue_is_sent_to_publish(self) -> None:
        report = self.report_ticket(self.unpublished)

        assert report.steps == ()
        assert [SLUG in line and 'publish' in line for line in report.waiting] == [True]

    def test_a_closed_issue_whose_work_never_landed_is_put_to_the_owner(self) -> None:
        report = self.report_ticket(self.abandoned)

        assert (report.steps, report.waiting) == ((), ())
        assert [TICKET_ISSUE in note for note in report.notes] == [True]

    def test_a_closed_ticket_that_is_marked_done_needs_nothing(self) -> None:
        assert self.report_ticket(self.recorded) == Report()
