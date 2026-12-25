"""The root of every way a plan is refused, and the refusal that lists all of them."""

from typing import TYPE_CHECKING

from red_thread_core.errors import RedThreadError

if TYPE_CHECKING:
    from collections.abc import Sequence


class PlanError(RedThreadError):
    pass


class PlanRejectedError(PlanError):
    def __init__(self, *, problems: Sequence[PlanError]) -> None:
        self.problems = tuple(problems)
        listed = '\n'.join(f'- {problem}' for problem in self.problems)
        super().__init__(
            f'the plan is not sound. Fix each problem below, then check again.\n{listed}'
        )
