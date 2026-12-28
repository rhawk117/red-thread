"""WorkFinder: which pull request a ticket has, and which lower ticket it waits for."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.epics.policy import WorktreeStack
from red_thread_plans.issues.policy import LandingPolicy
from red_thread_plans.progress.domain import TicketEvidence
from red_thread_plans.progress.policy import WorkFinder

from tests.params import as_params
from tests.plans.epics.builders import BASE, create_epic_frontmatter
from tests.plans.epics.memory import create_ticket_plan
from tests.plans.issues.builders import create_pull, name_pull
from tests.plans.progress.builders import (
    create_commit,
    create_event,
    create_open_pull,
    create_record,
    create_ticket,
    tell_time,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from red_thread_plans.domain import Status
    from red_thread_plans.issues.domain import PullRequest
    from red_thread_plans.progress.policy import TicketWork

BOTTOM = 'count-attempts'
MIDDLE = 'cap-attempts'
TOP = 'log-attempts'
SLUGS = (BOTTOM, MIDDLE, TOP)
LONG_AGO = -7 * 24 * 60


@dataclass(slots=True, kw_only=True, frozen=True)
class Stack:
    pulls: Mapping[str, tuple[PullRequest, ...]] = field(default_factory=dict)
    statuses: Mapping[str, Status] = field(default_factory=dict)

    def find(self, slug: str, evidence: TicketEvidence | None = None) -> TicketWork:
        tickets = tuple(map(create_ticket, SLUGS))
        plans = {
            name: create_ticket_plan(name, status=self.statuses.get(name, 'accepted'))
            for name in SLUGS
        }
        created = {plan.work_branch: plan.created for plan in plans.values()}
        finder = WorkFinder(
            stack=WorktreeStack(epic=create_epic_frontmatter(), tickets=tickets, plans=plans),
            landing=LandingPolicy(target=BASE, pulls=self.pulls, created=created),
        )
        return finder.find(tickets[SLUGS.index(slug)], evidence or TicketEvidence())


@dataclass(slots=True, kw_only=True, frozen=True)
class PullChoice:
    name: str
    pulls: tuple[PullRequest, ...]
    chosen: int | None
    marks: tuple[pytest.MarkDecorator, ...] = ()


@dataclass(slots=True, kw_only=True, frozen=True)
class Blocking:
    name: str
    stack: Stack
    waits_for: str | None
    marks: tuple[pytest.MarkDecorator, ...] = ()


def pull_choice_cases() -> pytest.MarkDecorator:
    landed = create_pull(BASE, number=10)
    closed = create_pull(BASE, number=9, state='CLOSED', merged_at=None)
    given_up = closed.replace_with(closed_at=tell_time(LONG_AGO))
    since = closed.replace_with(created_at=tell_time(LONG_AGO), closed_at=tell_time(1))
    stacked = create_pull(BOTTOM, number=8)
    fork = create_pull(BASE, number=7, is_cross_repository=True)
    choices = (
        PullChoice(name='none', pulls=(), chosen=None),
        PullChoice(name='open-over-landed', pulls=(landed, create_open_pull(number=11)), chosen=11),
        PullChoice(name='landed-over-closed', pulls=(closed, landed), chosen=10),
        PullChoice(name='landed-over-stacked', pulls=(stacked, landed), chosen=10),
        PullChoice(name='stacked-over-closed', pulls=(closed, stacked), chosen=8),
        PullChoice(name='only-closed', pulls=(closed,), chosen=9),
        PullChoice(name='given-up-before-the-plan', pulls=(given_up,), chosen=None),
        PullChoice(name='closed-since-the-plan', pulls=(since,), chosen=9),
        PullChoice(name='from-a-fork', pulls=(fork,), chosen=None),
    )
    return pytest.mark.parametrize('choice', as_params(choices))


def blocking_cases() -> pytest.MarkDecorator:
    closed = create_pull(BASE, state='CLOSED', merged_at=None)
    blockings = (
        Blocking(name='nothing-built', stack=Stack(), waits_for=MIDDLE),
        Blocking(
            name='only-the-bottom-built',
            stack=Stack(pulls={BOTTOM: (create_open_pull(),)}),
            waits_for=MIDDLE,
        ),
        Blocking(
            name='nearest-in-review',
            stack=Stack(pulls={MIDDLE: (create_open_pull(BOTTOM),)}),
            waits_for=None,
        ),
        Blocking(
            name='nearest-merged-into-its-stack',
            stack=Stack(pulls={MIDDLE: (create_pull(BOTTOM),)}),
            waits_for=MIDDLE,
        ),
        Blocking(
            name='nearest-landed',
            stack=Stack(pulls={MIDDLE: (create_pull(BASE),)}),
            waits_for=None,
        ),
        Blocking(name='nearest-closed', stack=Stack(pulls={MIDDLE: (closed,)}), waits_for=MIDDLE),
        Blocking(name='nearest-done', stack=Stack(statuses={MIDDLE: 'done'}), waits_for=None),
    )
    return pytest.mark.parametrize('blocking', as_params(blockings))


def later_work_cases() -> pytest.MarkDecorator:
    handed_out = create_event('handed_out', 20)
    before = TicketEvidence(briefs=create_record(handed_out), commits=(create_commit(minutes=25),))
    stopped = create_record(handed_out, create_event('returned', 35))
    again = create_record(handed_out, create_event('handed_out', 40))
    works = (
        pytest.param(TicketEvidence(), True, id='nothing'),
        pytest.param(before, True, id='all-before-it-was-closed'),
        pytest.param(before.replace_with(briefs=stopped), True, id='an-agent-stopping-since'),
        pytest.param(before.replace_with(briefs=again), False, id='a-brief-handed-out-since'),
        pytest.param(
            before.replace_with(commits=(create_commit(minutes=45),)), False, id='a-commit-since'
        ),
    )
    return pytest.mark.parametrize(('evidence', 'is_ended'), works)


class TestWorkFinder:
    @pull_choice_cases()
    def test_the_pull_request_that_says_most_about_the_ticket_is_chosen(
        self, choice: PullChoice
    ) -> None:
        pull = Stack(pulls={MIDDLE: choice.pulls}).find(MIDDLE).pull

        chosen = None if choice.chosen is None else name_pull(choice.chosen)
        assert (None if pull is None else pull.url) == chosen

    @later_work_cases()
    def test_a_closed_pull_request_ends_its_ticket_until_work_goes_on(
        self, evidence: TicketEvidence, is_ended: bool
    ) -> None:
        closed = create_pull(BASE, state='CLOSED', merged_at=None, closed_at=tell_time(30))

        pull = Stack(pulls={MIDDLE: (closed,)}).find(MIDDLE, evidence).pull

        assert (pull is not None) == is_ended

    @blocking_cases()
    def test_a_ticket_waits_for_the_one_right_below_until_it_can_be_built_on(
        self, blocking: Blocking
    ) -> None:
        assert blocking.stack.find(TOP).waits_for == blocking.waits_for

    def test_the_lowest_ticket_waits_for_nothing(self) -> None:
        assert Stack().find(BOTTOM).waits_for is None

    def test_a_merge_into_the_ticket_below_lands_once_that_branch_does(self) -> None:
        above = {MIDDLE: (create_pull(BOTTOM, merged_at=tell_time(10)),)}
        below = {BOTTOM: (create_pull(BASE, number=11, merged_at=tell_time(20)),)}

        assert not Stack(pulls=above).find(MIDDLE).has_landed
        assert Stack(pulls={**above, **below}).find(MIDDLE).has_landed
