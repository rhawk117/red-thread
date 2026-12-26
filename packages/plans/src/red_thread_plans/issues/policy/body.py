"""Whether a plan and its body may be published: its status, and what the body may come to."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from red_thread_casefile.lenses import count_lines

from red_thread_plans.issues.errors import (
    IssueOverBudgetError,
    IssueTooLongError,
    TicketOfEpicError,
    UnacceptedPlanError,
)
from red_thread_plans.issues.signature import sign_body

if TYPE_CHECKING:
    from red_thread_plans.domain import Frontmatter

BODY_LIMIT = 65_536


def get_standing_problem(
    frontmatter: Frontmatter,
) -> TicketOfEpicError | UnacceptedPlanError | None:
    if frontmatter.epic is not None:
        return TicketOfEpicError(epic=frontmatter.epic)

    if frontmatter.status == 'draft':
        return UnacceptedPlanError(label=f'plan {frontmatter.id}')

    return None


@dataclass(slots=True, kw_only=True, frozen=True)
class BodyPolicy:
    label: str
    body: str
    budget: int

    def get_budget_problem(self) -> IssueOverBudgetError | None:
        lines = count_lines(self.body)
        if lines > self.budget:
            return IssueOverBudgetError(label=self.label, lines=lines, budget=self.budget)

        return None

    def get_length_problem(self) -> IssueTooLongError | None:
        length = len(sign_body(self.body))
        if length > BODY_LIMIT:
            return IssueTooLongError(label=self.label, length=length, limit=BODY_LIMIT)

        return None
