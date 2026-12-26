"""What makes an epic and its tickets' plans name each other, asked once the epic's id is right."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from red_thread_plans.epics.errors import UnclaimedPlanError, UnlinkedPlanError
from red_thread_plans.fields import get_id_problem

if TYPE_CHECKING:
    from collections.abc import Mapping

    from red_thread_plans.domain import Frontmatter
    from red_thread_plans.epics.domain import EpicDocument
    from red_thread_plans.policy import Problems


@dataclass(slots=True, kw_only=True, frozen=True)
class LinkPolicy:
    home: str
    document: EpicDocument
    plans: Mapping[str, Frontmatter]
    unclaimed: Mapping[str, Frontmatter]

    @property
    def epic_id(self) -> str:
        return self.document.frontmatter.id

    def get_unlinked_issues(self) -> Problems:
        planned = ((ticket, self.plans.get(ticket.slug)) for ticket in self.document.tickets)
        return tuple(
            UnlinkedPlanError(ticket=ticket, epic=self.epic_id)
            for ticket, plan in planned
            if plan is not None and plan.epic != self.epic_id
        )

    def get_unclaimed_issues(self) -> Problems:
        unclaimed = self.unclaimed.items()
        return tuple(UnclaimedPlanError(plan=plan_id, record=plan) for plan_id, plan in unclaimed)

    def get_link_issues(self) -> Problems:
        if get_id_problem(self.epic_id, self.home):
            return ()

        return (*self.get_unlinked_issues(), *self.get_unclaimed_issues())
