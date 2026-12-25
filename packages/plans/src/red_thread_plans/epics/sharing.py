"""What no two tickets of an epic may share: an issue, or a branch and the base it is cut from."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from red_thread_plans.epics.errors import SharedValueError
from red_thread_plans.epics.util import group_holders

if TYPE_CHECKING:
    from collections.abc import Mapping

    from red_thread_plans.domain import Frontmatter
    from red_thread_plans.epics.domain import EpicDocument, EpicTicket


def list_shared(field_name: str, held: Mapping[str, str]) -> tuple[SharedValueError, ...]:
    return tuple(
        SharedValueError(field=field_name, value=value, holders=holders)
        for value, holders in group_holders(held).items()
        if len(holders) > 1
    )


@dataclass(slots=True, kw_only=True, frozen=True)
class SharingPolicy:
    document: EpicDocument
    plans: Mapping[str, Frontmatter] = field(default_factory=dict)

    def list_holders(self, tickets: tuple[EpicTicket, ...]) -> dict[str, Frontmatter]:
        by_plan = {ticket.plan: ticket.slug for ticket in tickets if ticket.slug in self.plans}
        return {f'ticket {slug}': self.plans[slug] for slug in by_plan.values()}

    @property
    def issues(self) -> dict[str, str]:
        holders = self.list_holders(self.document.tickets)
        own = {'the epic': self.document.frontmatter.issue}
        tickets = {name: plan.issue for name, plan in holders.items()}
        return {name: issue for name, issue in (own | tickets).items() if issue is not None}

    @property
    def branches(self) -> dict[str, str]:
        holders = self.list_holders(self.document.live)
        tickets = {name: plan.work_branch for name, plan in holders.items()}
        return {'the base of the epic': self.document.frontmatter.base, **tickets}

    def get_sharing_issues(self) -> tuple[SharedValueError, ...]:
        return (*list_shared('issue', self.issues), *list_shared('branch', self.branches))
