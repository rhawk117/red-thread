"""BodyPolicy: a body is sent only within the budget of its lines and GitHub's length limit."""

from dataclasses import dataclass
from types import NoneType

import pytest
from red_thread_plans.issues.errors import IssueOverBudgetError, IssueTooLongError
from red_thread_plans.issues.policy import BodyPolicy
from red_thread_plans.issues.signature import sign_body

from tests.params import as_params

LABEL = 'ticket cap-attempts'


@dataclass(slots=True, kw_only=True, frozen=True)
class BodyBoundary:
    name: str
    body: str
    problem: type[object]
    marks: tuple[pytest.MarkDecorator, ...] = ()


def issue_budget_boundary_cases(budget: int) -> pytest.MarkDecorator:
    at_limit = 'Count it.\n' * budget
    spaced = 'Count it.\n\n  \n' * budget
    boundaries = (
        BodyBoundary(name='empty', body='', problem=NoneType),
        BodyBoundary(name='at-limit', body=at_limit, problem=NoneType),
        BodyBoundary(name='at-limit-with-blank-lines', body=spaced, problem=NoneType),
        BodyBoundary(
            name='one-over-limit', body=f'{at_limit}Stop it.\n', problem=IssueOverBudgetError
        ),
    )
    return pytest.mark.parametrize('boundary', as_params(boundaries))


def issue_length_boundary_cases(limit: int) -> pytest.MarkDecorator:
    room = limit - len(sign_body(''))
    boundaries = (
        BodyBoundary(name='empty', body='', problem=NoneType),
        BodyBoundary(name='at-limit', body='x' * room, problem=NoneType),
        BodyBoundary(name='at-limit-in-longer-bytes', body='é' * room, problem=NoneType),
        BodyBoundary(name='one-over-limit', body='x' * (room + 1), problem=IssueTooLongError),
    )
    return pytest.mark.parametrize('boundary', as_params(boundaries))


class TestBodyPolicy:
    budget = 5
    github_limit = 65_536

    def find_problem(self, body: str) -> IssueOverBudgetError | None:
        return BodyPolicy(label=LABEL, body=body, budget=self.budget).get_budget_problem()

    def find_length_problem(self, body: str) -> IssueTooLongError | None:
        return BodyPolicy(label=LABEL, body=body, budget=self.budget).get_length_problem()

    @issue_budget_boundary_cases(budget)
    def test_the_budget_counts_the_lines_that_hold_text(self, boundary: BodyBoundary) -> None:
        assert type(self.find_problem(boundary.body)) is boundary.problem

    def test_a_body_over_budget_is_named_with_its_count(self) -> None:
        problem = self.find_problem('Count it.\n' * (self.budget + 2))

        assert isinstance(problem, IssueOverBudgetError)
        assert (problem.label, problem.lines, problem.budget) == (LABEL, 7, self.budget)

    @issue_length_boundary_cases(github_limit)
    def test_the_limit_counts_the_characters_with_the_signature(
        self, boundary: BodyBoundary
    ) -> None:
        assert type(self.find_length_problem(boundary.body)) is boundary.problem

    def test_a_body_over_the_limit_is_named_with_its_length(self) -> None:
        problem = self.find_length_problem('x' * self.github_limit)

        assert isinstance(problem, IssueTooLongError)
        assert (problem.label, problem.limit) == (LABEL, self.github_limit)
        assert problem.length > problem.limit
