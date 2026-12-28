"""TicketPolicy: where a ticket stands and how long it was built and reviewed."""

from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.progress.domain import TicketEvidence
from red_thread_plans.progress.policy import TicketPolicy, TicketWork

from tests.params import as_labelled_params, as_params
from tests.plans.epics.memory import create_ticket_plan
from tests.plans.issues.builders import create_pull, name_issue, name_pull
from tests.plans.progress.builders import (
    LATER,
    NOW,
    create_commit,
    create_event,
    create_open_pull,
    create_record,
    create_ticket,
    tell_time,
)

if TYPE_CHECKING:
    from red_thread_plans.progress.domain import TicketProgress, TicketState

SLUG = 'cap-attempts'
LOWER = 'count-attempts'
ISSUE = name_issue(2)
PLAN = create_ticket_plan(SLUG, issue=ISSUE)
UNPLANNED = TicketWork(ticket=create_ticket(SLUG))
PUBLISHED = UNPLANNED.replace_with(plan=PLAN)
HANDED_OUT = TicketEvidence(briefs=create_record(create_event('handed_out')))
COMMITTED = TicketEvidence(commits=(create_commit(),))
STARTED = PUBLISHED.replace_with(evidence=HANDED_OUT)
MERGED = create_pull('main', created_at=tell_time(20), merged_at=tell_time(50))
CLOSED = create_pull('main', state='CLOSED', created_at=tell_time(20), merged_at=None)


@dataclass(slots=True, kw_only=True, frozen=True)
class Standing:
    name: str
    work: TicketWork
    state: TicketState
    building: int | None = None
    review: int | None = None
    marks: tuple[pytest.MarkDecorator, ...] = ()


def count_minutes(minutes: int | None) -> timedelta | None:
    return None if minutes is None else timedelta(minutes=minutes)


def standing_cases() -> pytest.MarkDecorator:
    draft = create_ticket_plan(SLUG, status='draft', issue=ISSUE)
    done = create_ticket_plan(SLUG, status='done', issue=ISSUE)
    standings = (
        Standing(name='no-plan', work=UNPLANNED, state='planning'),
        Standing(name='draft-plan', work=PUBLISHED.replace_with(plan=draft), state='planning'),
        Standing(
            name='no-issue',
            work=PUBLISHED.replace_with(plan=create_ticket_plan(SLUG)),
            state='unpublished',
        ),
        Standing(name='nothing-below', work=PUBLISHED, state='ready'),
        Standing(
            name='below-unbuilt', work=PUBLISHED.replace_with(waits_for=LOWER), state='waiting'
        ),
        Standing(
            name='issue-closed',
            work=PUBLISHED.replace_with(evidence=TicketEvidence(is_issue_closed=True)),
            state='closed',
        ),
        Standing(
            name='issue-closed-after-a-commit',
            work=PUBLISHED.replace_with(evidence=COMMITTED.replace_with(is_issue_closed=True)),
            state='closed',
        ),
        Standing(name='brief-handed-out', work=STARTED, state='building', building=LATER),
        Standing(
            name='commit-made',
            work=PUBLISHED.replace_with(evidence=COMMITTED),
            state='building',
            building=LATER,
        ),
        Standing(
            name='built-before-the-ticket-below',
            work=STARTED.replace_with(waits_for=LOWER),
            state='building',
            building=LATER,
        ),
        Standing(
            name='draft-pull',
            work=STARTED.replace_with(pull=create_open_pull(minutes=20, is_draft=True)),
            state='building',
            building=LATER,
        ),
        Standing(
            name='open-pull',
            work=STARTED.replace_with(pull=create_open_pull(minutes=20)),
            state='in_review',
            building=20,
            review=40,
        ),
        Standing(
            name='pull-without-a-known-start',
            work=PUBLISHED.replace_with(pull=create_open_pull(minutes=20)),
            state='in_review',
            review=40,
        ),
        Standing(
            name='landed',
            work=STARTED.replace_with(pull=MERGED, has_landed=True),
            state='merged',
            building=20,
            review=30,
        ),
        Standing(
            name='merged-into-the-branch-below',
            work=STARTED.replace_with(pull=MERGED),
            state='stacked',
            building=20,
            review=30,
        ),
        Standing(
            name='pull-closed', work=STARTED.replace_with(pull=CLOSED), state='closed', building=20
        ),
        Standing(name='plan-done', work=PUBLISHED.replace_with(plan=done), state='merged'),
    )
    return pytest.mark.parametrize('standing', as_params(standings))


def first_sign_cases() -> pytest.MarkDecorator:
    events = (create_event('handed_out', 5), create_event('returned', 10))
    commits = (create_commit(minutes=45), create_commit(minutes=15))
    first = create_commit()
    signs = {
        'a-brief': TicketEvidence(
            briefs=create_record(create_event('handed_out'), *events), commits=commits
        ),
        'a-commit': TicketEvidence(
            briefs=create_record(*events), commits=(*commits, first, create_commit(minutes=30))
        ),
    }
    return pytest.mark.parametrize('evidence', as_labelled_params(signs))


def report(work: TicketWork) -> TicketProgress:
    return TicketPolicy(work=work, now=NOW).report()


class TestTicketPolicy:
    @standing_cases()
    def test_the_work_of_a_ticket_gives_its_state_and_its_times(self, standing: Standing) -> None:
        ticket = report(standing.work)

        assert ticket.state == standing.state
        assert ticket.building == count_minutes(standing.building)
        assert ticket.review == count_minutes(standing.review)

    def test_only_a_waiting_ticket_names_what_it_waits_for(self) -> None:
        waiting = PUBLISHED.replace_with(waits_for=LOWER)

        assert report(waiting).waits_for == LOWER
        assert report(waiting.replace_with(evidence=HANDED_OUT)).waits_for is None

    def test_a_commit_dated_after_the_pull_request_counts_no_time(self) -> None:
        late = TicketEvidence(commits=(create_commit(minutes=30),))
        work = PUBLISHED.replace_with(evidence=late, pull=create_open_pull(minutes=20))

        assert report(work).building == timedelta()

    @first_sign_cases()
    def test_building_starts_at_the_first_brief_or_commit(self, evidence: TicketEvidence) -> None:
        work = PUBLISHED.replace_with(evidence=evidence, pull=create_open_pull(minutes=50))

        assert report(work).building == timedelta(minutes=50)

    def test_a_ticket_links_its_issue_and_its_pull_request(self) -> None:
        ticket = report(STARTED.replace_with(pull=create_open_pull(number=12)))

        assert (ticket.slug, ticket.issue, ticket.pull) == (SLUG, ISSUE, name_pull(12))

    def test_a_brief_named_in_a_commit_of_the_ticket_is_committed(self) -> None:
        evidence = TicketEvidence(
            briefs=create_record(T1='Count', T2='Stop'),
            commits=(create_commit('feat: count (T1)'),),
        )

        ticket = report(PUBLISHED.replace_with(evidence=evidence))

        assert [task.state for task in ticket.tasks] == ['committed', 'not_started']
