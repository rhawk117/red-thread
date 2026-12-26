"""What keeps tickets apart on GitHub and in git: each has an issue and a branch of its own."""

from dataclasses import dataclass, field
from itertools import permutations
from typing import TYPE_CHECKING

from red_thread_plans.epics.errors import NestedBranchError, SharedValueError
from red_thread_plans.epics.util import group_holders

if TYPE_CHECKING:
    from collections.abc import Mapping

    from red_thread_plans.domain import Frontmatter
    from red_thread_plans.epics.domain import EpicDocument, EpicTicket
    from red_thread_plans.policy import Problems


def list_shared(field_name: str, held: Mapping[str, str]) -> tuple[SharedValueError, ...]:
    return tuple(
        SharedValueError(field=field_name, value=value, holders=holders)
        for value, holders in group_holders(held).items()
        if len(holders) > 1
    )


def list_nested(branches: Mapping[str, str]) -> tuple[NestedBranchError, ...]:
    return tuple(
        NestedBranchError(outer=outer, inner=inner, holders=(above, below))
        for (above, outer), (below, inner) in permutations(branches.items(), 2)
        if inner.startswith(f'{outer}/')
    )


@dataclass(slots=True, kw_only=True, frozen=True)
class SharingPolicy:
    document: EpicDocument
    plans: Mapping[str, Frontmatter] = field(default_factory=dict)

    def list_holders(self, tickets: tuple[EpicTicket, ...]) -> dict[str, Frontmatter]:
        by_plan = {ticket.plan: ticket for ticket in tickets if ticket.slug in self.plans}
        return {ticket.label: self.plans[ticket.slug] for ticket in by_plan.values()}

    @property
    def issues(self) -> dict[str, str]:
        holders = self.list_holders(self.document.tickets)
        own = {'the epic': self.document.frontmatter.issue}
        tickets = {name: plan.issue for name, plan in holders.items()}
        return {name: issue for name, issue in (own | tickets).items() if issue is not None}

    def list_branches(self, holders: Mapping[str, Frontmatter]) -> dict[str, str]:
        tickets = {name: plan.work_branch for name, plan in holders.items()}
        return {'the base of the epic': self.document.frontmatter.base, **tickets}

    def get_sharing_issues(self) -> Problems:
        live = self.list_holders(self.document.live)
        undone = {name: plan for name, plan in live.items() if not plan.is_done}
        return (
            *list_shared('issue', self.issues),
            *list_shared('branch', self.list_branches(live)),
            *list_nested(self.list_branches(undone)),
        )
