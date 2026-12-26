"""WorktreeStack: what a ticket is cut from, what it waits for and which issues block it."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from red_thread_plans.epics.policy import OUT_OF_DATE, WorktreeStack

from tests.params import as_params
from tests.plans.epics.builders import BASE, create_epic_frontmatter, create_fields, place_ticket
from tests.plans.epics.memory import create_ticket_plan
from tests.plans.issues.builders import name_issue

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping

    from red_thread_plans.domain import Status
    from red_thread_plans.epics.domain import EpicTicket

BOTTOM = place_ticket('count', create_fields())
MIDDLE = place_ticket('cap', create_fields(after=('count',)))
TOP = place_ticket('log', create_fields())
LAST = place_ticket('show', create_fields(after=('count',)))
TICKETS = (BOTTOM, MIDDLE, TOP, LAST)
SLUGS = tuple(ticket.slug for ticket in TICKETS)
ISSUES = {slug: name_issue(number) for number, slug in enumerate(SLUGS, 1)}
ACCEPTED: dict[str, Status] = dict.fromkeys(SLUGS, 'accepted')


def name_branch(slug: str) -> str:
    return f'work/{slug}'


def create_stack(
    statuses: Mapping[str, Status], issues: Mapping[str, str] | None = None
) -> WorktreeStack:
    held = issues or {}
    plans = {
        slug: create_ticket_plan(slug, status=status, issue=held.get(slug)).replace_with(
            branch=name_branch(slug)
        )
        for slug, status in statuses.items()
    }
    return WorktreeStack(epic=create_epic_frontmatter(), tickets=TICKETS, plans=plans)


def finish(done: Collection[str], issues: Mapping[str, str] | None = None) -> WorktreeStack:
    return create_stack({**ACCEPTED, **dict.fromkeys(done, 'done')}, issues)


@dataclass(slots=True, kw_only=True, frozen=True)
class CutCase:
    name: str
    ticket: EpicTicket
    done: tuple[str, ...]
    base: str
    below: str | None
    marks: tuple[pytest.MarkDecorator, ...] = ()


@dataclass(slots=True, kw_only=True, frozen=True)
class WaitCase:
    name: str
    ticket: EpicTicket = TOP
    statuses: dict[str, Status]
    words: tuple[str, ...] = ()
    marks: tuple[pytest.MarkDecorator, ...] = ()


@dataclass(slots=True, kw_only=True, frozen=True)
class BlockerCase:
    name: str
    ticket: EpicTicket
    blockers: tuple[str, ...]
    done: tuple[str, ...] = ()
    issues: Mapping[str, str] = field(default_factory=ISSUES.copy)
    marks: tuple[pytest.MarkDecorator, ...] = ()


def stack_cut_cases() -> pytest.MarkDecorator:
    cases = (
        CutCase(name='bottom', ticket=BOTTOM, done=(), base=BASE, below=None),
        CutCase(
            name='on-the-ticket-below',
            ticket=TOP,
            done=(),
            base=name_branch('cap'),
            below='Build cap',
        ),
        CutCase(
            name='bottom-done',
            ticket=TOP,
            done=('count',),
            base=name_branch('cap'),
            below='Build cap',
        ),
        CutCase(
            name='only-the-ticket-below-done',
            ticket=TOP,
            done=('cap',),
            base=name_branch('count'),
            below='Build count',
        ),
        CutCase(
            name='every-lower-ticket-done',
            ticket=TOP,
            done=('count', 'cap'),
            base=BASE,
            below=None,
        ),
        CutCase(
            name='only-a-higher-ticket-done', ticket=BOTTOM, done=('log',), base=BASE, below=None
        ),
    )
    return pytest.mark.parametrize('case', as_params(cases))


def stack_wait_cases() -> pytest.MarkDecorator:
    cases = (
        WaitCase(
            name='no-plan-of-its-own',
            statuses={'count': 'accepted', 'cap': 'accepted'},
            words=('ticket log has no plan',),
        ),
        WaitCase(
            name='draft-plan-of-its-own',
            statuses={**ACCEPTED, 'log': 'draft'},
            words=('ticket log has a draft plan', 'when a plan.md.accepted lies beside it'),
        ),
        WaitCase(
            name='draft-plan-below',
            statuses={**ACCEPTED, 'cap': 'draft'},
            words=('ticket log', 'stacked on cap', 'draft plan', 'plan.md.accepted lies beside'),
        ),
        WaitCase(
            name='no-plan-below',
            statuses={'count': 'done', 'log': 'accepted'},
            words=('ticket log', 'stacked on cap', 'no plan'),
        ),
        WaitCase(
            name='lowest-of-two-named',
            statuses={**ACCEPTED, 'count': 'draft', 'cap': 'draft'},
            words=('ticket log', 'stacked on count'),
        ),
    )
    return pytest.mark.parametrize('case', as_params(cases))


def stack_ready_cases() -> pytest.MarkDecorator:
    cases = (
        WaitCase(name='every-plan-accepted', statuses=ACCEPTED),
        WaitCase(name='lower-tickets-done', statuses={**ACCEPTED, 'count': 'done', 'cap': 'done'}),
        WaitCase(
            name='draft-plan-above', ticket=BOTTOM, statuses={'count': 'accepted', 'cap': 'draft'}
        ),
    )
    return pytest.mark.parametrize('case', as_params(cases))


def stack_blocker_cases() -> pytest.MarkDecorator:
    cases = (
        BlockerCase(name='bottom', ticket=BOTTOM, blockers=()),
        BlockerCase(name='one-below', ticket=MIDDLE, blockers=('count',)),
        BlockerCase(name='only-the-nearest-of-two-below', ticket=TOP, blockers=('cap',)),
        BlockerCase(name='the-one-below-and-the-one-named', ticket=LAST, blockers=('count', 'log')),
        BlockerCase(
            name='one-without-an-issue-yet',
            ticket=LAST,
            issues={'count': ISSUES['count']},
            blockers=('count',),
        ),
        BlockerCase(
            name='the-one-below-is-done-and-the-next-is-not',
            ticket=TOP,
            done=('cap',),
            blockers=('count', 'cap'),
        ),
        BlockerCase(
            name='only-a-lower-one-is-done', ticket=TOP, done=('count',), blockers=('cap',)
        ),
        BlockerCase(
            name='every-lower-one-is-done', ticket=TOP, done=('count', 'cap'), blockers=('cap',)
        ),
    )
    return pytest.mark.parametrize('case', as_params(cases))


class TestPlace:
    @stack_cut_cases()
    def test_a_ticket_is_cut_from_the_nearest_lower_ticket_that_is_not_done(
        self, case: CutCase
    ) -> None:
        place = finish(case.done).place(case.ticket)

        assert (place.base, place.below) == (case.base, case.below)

    @given(done=st.sets(st.sampled_from(SLUGS)), ticket=st.sampled_from(TICKETS))
    def test_no_ticket_is_cut_from_a_done_one_or_from_itself(
        self, done: set[str], ticket: EpicTicket
    ) -> None:
        base = finish(done).place(ticket).base

        assert base not in set(map(name_branch, {*done, ticket.slug}))

    @given(done=st.sets(st.sampled_from(SLUGS)))
    def test_a_ticket_keeps_its_position_while_others_are_done(self, done: set[str]) -> None:
        places = map(finish(done).place, TICKETS)

        assert [(place.position, place.size) for place in places] == [
            (1, 4),
            (2, 4),
            (3, 4),
            (4, 4),
        ]


class TestWaiting:
    @pytest.fixture
    def redrafted(self) -> WorktreeStack:
        return create_stack({**ACCEPTED, 'cap': 'draft'}, ISSUES)

    @stack_wait_cases()
    def test_a_ticket_waits_for_its_plan_and_for_each_plan_below(self, case: WaitCase) -> None:
        reason = create_stack(case.statuses).get_waiting_reason(case.ticket)

        assert reason is not None
        assert all(word in reason for word in case.words), reason

    @stack_ready_cases()
    def test_a_ticket_on_accepted_or_done_plans_is_ready(self, case: WaitCase) -> None:
        assert create_stack(case.statuses, ISSUES).get_waiting_line(case.ticket) is None

    @stack_wait_cases()
    def test_a_ticket_with_no_issue_is_told_only_what_it_waits_for(self, case: WaitCase) -> None:
        stack = create_stack(case.statuses)

        assert stack.get_waiting_line(case.ticket) == stack.get_waiting_reason(case.ticket)

    def test_a_published_ticket_that_waits_again_is_told_its_issue_is_out_of_date(
        self, redrafted: WorktreeStack
    ) -> None:
        line = redrafted.get_waiting_line(TOP) or ''

        assert 'stacked on cap, which has a draft plan' in line
        assert f'{ISSUES["log"]}, {OUT_OF_DATE}' in line


class TestBlockers:
    @stack_blocker_cases()
    def test_the_issues_below_and_named_block_a_ticket(self, case: BlockerCase) -> None:
        stack = finish(case.done, case.issues)

        blockers = stack.list_blockers(case.ticket)

        assert sorted(blockers) == sorted(ISSUES[slug] for slug in case.blockers)

    @given(done=st.sets(st.sampled_from(SLUGS)), ticket=st.sampled_from(TICKETS))
    def test_the_ticket_an_issue_names_as_its_base_blocks_it(
        self, done: set[str], ticket: EpicTicket
    ) -> None:
        stack = finish(done, ISSUES)
        base = stack.place(ticket).base
        blockers = set(stack.list_blockers(ticket))

        assert blockers >= {ISSUES[slug] for slug in SLUGS if name_branch(slug) == base}
