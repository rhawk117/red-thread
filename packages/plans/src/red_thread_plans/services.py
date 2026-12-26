"""The planner: starts a ticket's plan beside its cases, and checks a plan against them."""

from dataclasses import dataclass
from itertools import chain
from pathlib import Path, PurePath
from typing import TYPE_CHECKING

from red_thread_casefile.domain import CaseRecord, shorten_head
from red_thread_casefile.services.casefile import EXCLUDED
from red_thread_core.dto import DTO

from red_thread_plans.domain import Frontmatter, MissingCase, PlanDocument, find_state
from red_thread_plans.errors import NoCasesError, PlanRejectedError, PlanShapeError
from red_thread_plans.fields import get_title_problem
from red_thread_plans.policy import PlanPolicy, create_grounds, explain_missing_case
from red_thread_plans.schemas import read_plan, write_plan

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from red_thread_casefile.domain import CaseLedger
    from red_thread_core.codec import Codec
    from red_thread_core.store import SourceTree
    from red_thread_core.timekeeping import Clock

    from red_thread_plans.domain import Opening, Outline
    from red_thread_plans.errors import (
        CasePathError,
        UnknownCaseError,
        UnknownCasePathError,
    )
    from red_thread_plans.store import CaseShelf, PlanRepository


class Checked(DTO, frozen=True, kw_only=True, gc=False):
    criteria: int
    findings: int


class SoundPlan(DTO, frozen=True, kw_only=True, gc=False):
    path: Path
    document: PlanDocument
    records: dict[str, CaseRecord]


def alias_cases(case_ids: Sequence[str]) -> dict[str, str]:
    return {f'C{number}': case_id for number, case_id in enumerate(case_ids, 1)}


def count_grounds(document: PlanDocument) -> Checked:
    cited = chain.from_iterable(criterion.finding_ids for criterion in document.criteria)
    return Checked(criteria=len(document.criteria), findings=len(frozenset(cited)))


def gather_records(shelf: CaseShelf, cases: Mapping[str, str]) -> dict[str, CaseRecord]:
    found = ((alias, shelf.find(case_id)) for alias, case_id in cases.items())
    return {alias: record for alias, record in found if record is not None}


def get_ledgers(records: Mapping[str, CaseRecord]) -> dict[str, CaseLedger]:
    return {alias: record.ledger for alias, record in records.items()}


def trace_case(shelf: CaseShelf, case_id: str) -> str | None:
    parts = reversed(PurePath(case_id).parts)
    return next((part for part in parts if shelf.find(part) is not None), None)


def trace_cases(shelf: CaseShelf, cases: Mapping[str, str]) -> dict[str, str]:
    traced = ((alias, trace_case(shelf, case_id)) for alias, case_id in cases.items())
    return {alias: found for alias, found in traced if found is not None}


def get_case_problem(
    shelf: CaseShelf, case_ids: Sequence[str], state: Path | None = None
) -> NoCasesError | CasePathError | UnknownCasePathError | UnknownCaseError | None:
    if not case_ids:
        return NoCasesError()

    missing = next((case_id for case_id in case_ids if shelf.find(case_id) is None), None)
    if missing is not None:
        case = MissingCase(case_id=missing, found=trace_case(shelf, missing))
        return explain_missing_case(case, state)

    return None


@dataclass(slots=True, kw_only=True, frozen=True)
class Planner:
    shelf: CaseShelf
    plan: PlanRepository
    tree: SourceTree
    clock: Clock
    outline: Outline
    codec: Codec

    def stamp(self, opening: Opening) -> Frontmatter:
        head = self.tree.get_head()
        short_head = None if head is None else shorten_head(head)
        return Frontmatter(
            id=opening.id,
            title=opening.title,
            created=self.clock.now().date(),
            head=short_head,
            cases=alias_cases(opening.case_ids),
        )

    def open(self, opening: Opening) -> Path:
        state = find_state(self.plan.path)
        problem = get_title_problem(opening.title) or get_case_problem(
            self.shelf, opening.case_ids, state
        )
        if problem is not None:
            raise problem

        self.tree.exclude(EXCLUDED)
        return self.plan.create(write_plan(self.codec, self.stamp(opening), self.outline))

    def read(self) -> PlanDocument:
        document = read_plan(self.codec, self.plan.read())
        if isinstance(document, PlanShapeError):
            raise document

        return document

    def load(self, *, allows_retired: bool = False) -> SoundPlan:
        document = self.read()
        cases = document.frontmatter.cases
        records = gather_records(self.shelf, cases)
        missing = {alias: case_id for alias, case_id in cases.items() if alias not in records}
        policy = PlanPolicy(
            path=self.plan.path,
            document=document,
            grounds=create_grounds(get_ledgers(records)),
            outline=self.outline,
            missing=missing,
            traced=trace_cases(self.shelf, missing),
            allows_retired=allows_retired,
        )
        if problems := policy.get_plan_issues():
            raise PlanRejectedError(problems=problems)

        return SoundPlan(path=self.plan.path, document=document, records=records)

    def check(self) -> Checked:
        return count_grounds(self.load().document)
