"""BodyPolicy: a body is sent only when its lines that hold text are within the budget."""

from dataclasses import dataclass
from types import NoneType

import pytest
from red_thread_plans.issues.errors import IssueOverBudgetError
from red_thread_plans.issues.policy import BodyPolicy

from tests.params import as_params

LABEL = 'ticket cap-attempts'


@dataclass(slots=True, kw_only=True, frozen=True)
class BudgetBoundary:
    name: str
    body: str
    problem: type[object]
    marks: tuple[pytest.MarkDecorator, ...] = ()


def issue_budget_boundary_cases(budget: int) -> pytest.MarkDecorator:
    at_limit = 'Count it.\n' * budget
    spaced = 'Count it.\n\n  \n' * budget
    boundaries = (
        BudgetBoundary(name='empty', body='', problem=NoneType),
        BudgetBoundary(name='at-limit', body=at_limit, problem=NoneType),
        BudgetBoundary(name='at-limit-with-blank-lines', body=spaced, problem=NoneType),
        BudgetBoundary(
            name='one-over-limit', body=f'{at_limit}Stop it.\n', problem=IssueOverBudgetError
        ),
    )
    return pytest.mark.parametrize('boundary', as_params(boundaries))


class TestBodyPolicy:
    budget = 5

    def find_problem(self, body: str) -> IssueOverBudgetError | None:
        return BodyPolicy(label=LABEL, body=body, budget=self.budget).get_budget_problem()

    @issue_budget_boundary_cases(budget)
    def test_the_budget_counts_the_lines_that_hold_text(self, boundary: BudgetBoundary) -> None:
        assert type(self.find_problem(boundary.body)) is boundary.problem

    def test_a_body_over_budget_is_named_with_its_count(self) -> None:
        problem = self.find_problem('Count it.\n' * (self.budget + 2))

        assert isinstance(problem, IssueOverBudgetError)
        assert (problem.label, problem.lines, problem.budget) == (LABEL, 7, self.budget)
