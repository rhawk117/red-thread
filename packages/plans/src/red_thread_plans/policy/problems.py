"""What a policy of a plan or an epic returns: every fault it found, in reading order."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from red_thread_plans.errors import PlanError

type Problems = tuple[PlanError, ...]
