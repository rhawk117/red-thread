"""No two tickets share an issue or a branch, nor take the epic's own issue or its base."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.epics.errors import DuplicateNameError, SharedValueError

from tests.params import as_params
from tests.plans.epics.builders import BASE, create_fields
from tests.plans.epics.memory import EpicState, create_ticket_plan, open_epic
from tests.plans.issues.builders import name_issue

if TYPE_CHECKING:
    from red_thread_plans.domain import Frontmatter

CAP = 'cap-attempts'
LOG = 'log-attempts'
CAP_HOLDER = f'ticket {CAP}'
LOG_HOLDER = f'ticket {LOG}'
WORK = 'work'
FIRST, SECOND, THIRD = map(name_issue, (1, 2, 3))


@dataclass(slots=True, kw_only=True, frozen=True)
class SharedValue:
    name: str
    state: EpicState
    field: str
    value: str
    holders: tuple[str, str]
    marks: tuple[pytest.MarkDecorator, ...] = ()


@dataclass(slots=True, kw_only=True, frozen=True)
class SeparateValues:
    name: str
    state: EpicState
    marks: tuple[pytest.MarkDecorator, ...] = ()


def plan_cap(*, issue: str | None = None, branch: str | None = None) -> Frontmatter:
    return create_ticket_plan(CAP, issue=issue).replace_with(branch=branch)


def plan_log(*, issue: str | None = None, branch: str | None = None) -> Frontmatter:
    return create_ticket_plan(LOG, issue=issue).replace_with(branch=branch)


def pair_plans(
    cap: Frontmatter, log: Frontmatter, *, issue: str | None = None, dropped: str | None = None
) -> EpicState:
    tickets = {CAP: create_fields(plan=CAP), LOG: create_fields(plan=LOG, dropped=dropped)}
    return EpicState(tickets=tickets, plans=(cap, log), issue=issue)


def shared_issue_cases() -> pytest.MarkDecorator:
    cases = (
        SharedValue(
            name='two-tickets',
            state=pair_plans(plan_cap(issue=SECOND), plan_log(issue=SECOND)),
            field='issue',
            value=SECOND,
            holders=(CAP_HOLDER, LOG_HOLDER),
        ),
        SharedValue(
            name='a-ticket-and-its-epic',
            state=pair_plans(plan_cap(issue=FIRST), plan_log(), issue=FIRST),
            field='issue',
            value=FIRST,
            holders=('the epic', CAP_HOLDER),
        ),
        SharedValue(
            name='a-live-ticket-and-a-dropped-one',
            state=pair_plans(plan_cap(issue=SECOND), plan_log(issue=SECOND), dropped='not needed'),
            field='issue',
            value=SECOND,
            holders=(CAP_HOLDER, LOG_HOLDER),
        ),
    )
    return pytest.mark.parametrize('shared', as_params(cases))


def shared_branch_cases() -> pytest.MarkDecorator:
    cases = (
        SharedValue(
            name='two-tickets',
            state=pair_plans(plan_cap(branch=WORK), plan_log(branch=WORK)),
            field='branch',
            value=WORK,
            holders=(CAP_HOLDER, LOG_HOLDER),
        ),
        SharedValue(
            name='a-ticket-and-the-base',
            state=pair_plans(plan_cap(branch=BASE), plan_log()),
            field='branch',
            value=BASE,
            holders=('the base of the epic', CAP_HOLDER),
        ),
        SharedValue(
            name='a-named-branch-and-the-id-of-another-plan',
            state=pair_plans(plan_cap(branch=LOG), plan_log()),
            field='branch',
            value=LOG,
            holders=(CAP_HOLDER, LOG_HOLDER),
        ),
    )
    return pytest.mark.parametrize('shared', as_params(cases))


def separate_value_cases() -> pytest.MarkDecorator:
    cases = (
        SeparateValues(name='no-issue-yet', state=pair_plans(plan_cap(), plan_log())),
        SeparateValues(
            name='an-issue-and-a-branch-each',
            state=pair_plans(
                plan_cap(issue=SECOND, branch=WORK), plan_log(issue=THIRD), issue=FIRST
            ),
        ),
        SeparateValues(
            name='a-dropped-ticket-on-the-branch-of-a-live-one',
            state=pair_plans(plan_cap(branch=WORK), plan_log(branch=WORK), dropped='not needed'),
        ),
    )
    return pytest.mark.parametrize('separate', as_params(cases))


class TestSharedValues:
    def assert_named_alone_with_both_holders(self, shared: SharedValue) -> None:
        (problem,) = open_epic(shared.state).find_problems()
        assert isinstance(problem, SharedValueError), problem
        assert (problem.field, problem.value) == (shared.field, shared.value)
        assert problem.holders == shared.holders

    @pytest.mark.regression
    @shared_issue_cases()
    def test_an_issue_with_two_holders_is_refused(self, shared: SharedValue) -> None:
        self.assert_named_alone_with_both_holders(shared)

    @pytest.mark.regression
    @shared_branch_cases()
    def test_a_branch_with_two_holders_is_refused(self, shared: SharedValue) -> None:
        self.assert_named_alone_with_both_holders(shared)

    @pytest.mark.regression
    def test_two_tickets_on_one_plan_are_told_so_once(self) -> None:
        tickets = {CAP: create_fields(plan=CAP), LOG: create_fields(plan=CAP)}
        state = EpicState(tickets=tickets, plans=(plan_cap(issue=SECOND, branch=WORK),))

        (problem,) = open_epic(state).find_problems()

        assert isinstance(problem, DuplicateNameError), problem
        assert (problem.field, problem.name) == ('plan', CAP)

    @separate_value_cases()
    def test_tickets_that_share_neither_have_no_problem(self, separate: SeparateValues) -> None:
        assert open_epic(separate.state).find_problems() == ()
