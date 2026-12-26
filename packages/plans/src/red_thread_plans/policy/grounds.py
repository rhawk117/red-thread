"""The findings a plan or an epic can rest on, and what is wrong with an id that is not one."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from red_thread_plans.domain import RESTING_KINDS
from red_thread_plans.errors import (
    RetiredFindingError,
    UnknownFindingError,
    UnlistedCaseError,
    WrongFindingKindError,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from red_thread_casefile.domain import CaseFinding, CaseLedger

    from red_thread_plans.errors import PlanError


def find_alias(finding_id: str) -> str:
    return finding_id.partition('.')[0]


@dataclass(slots=True, kw_only=True, frozen=True)
class Grounds:
    live: Mapping[str, CaseFinding] = field(default_factory=dict)
    known: frozenset[str] = frozenset()
    aliases: frozenset[str] = frozenset()

    @property
    def retired(self) -> frozenset[str]:
        return self.known.difference(self.live)

    def get_finding_id_problem(self, line: int, finding_id: str) -> PlanError | None:
        alias = find_alias(finding_id)
        if alias not in self.aliases:
            return UnlistedCaseError(line=line, finding_id=finding_id, alias=alias)

        if finding_id not in self.known:
            return UnknownFindingError(line=line, finding_id=finding_id)

        if finding_id not in self.live:
            return RetiredFindingError(line=line, finding_id=finding_id)

        return None

    def get_resting_problem(self, line: int, finding_id: str) -> PlanError | None:
        if problem := self.get_finding_id_problem(line, finding_id):
            return problem

        kind = self.live[finding_id].kind
        if kind not in RESTING_KINDS:
            return WrongFindingKindError(line=line, finding_id=finding_id, kind=kind)

        return None


def create_grounds(ledgers: Mapping[str, CaseLedger]) -> Grounds:
    cited = ledgers.items()
    live = {
        f'{alias}.{finding.finding_id}': finding
        for alias, ledger in cited
        for finding in ledger.live
    }
    known = frozenset(
        f'{alias}.{finding_id}' for alias, ledger in cited for finding_id in ledger.finding_ids
    )
    return Grounds(live=live, known=known, aliases=frozenset(ledgers))
