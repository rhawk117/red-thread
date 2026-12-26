"""What makes the cases a frontmatter lists sound: each under an alias, by its id, and there."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from red_thread_plans.domain import ALIAS, MissingCase
from red_thread_plans.errors import (
    CasePathError,
    EmptyCasesError,
    MalformedAliasError,
    UnknownCaseError,
    UnknownCasePathError,
)

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from red_thread_plans.policy.problems import Problems


def get_alias_issues(cases: Mapping[str, str]) -> Problems:
    return tuple(
        MalformedAliasError(alias=alias, case_id=case_id)
        for alias, case_id in cases.items()
        if not ALIAS.fullmatch(alias)
    )


def explain_missing_case(
    case: MissingCase, state: Path | None = None
) -> CasePathError | UnknownCasePathError | UnknownCaseError:
    if case.found is not None:
        return CasePathError(alias=case.alias, case_id=case.case_id, name=case.found)

    if case.is_path:
        return UnknownCasePathError(alias=case.alias, case_id=case.case_id, state=state)

    return UnknownCaseError(alias=case.alias, case_id=case.case_id, state=state)


@dataclass(slots=True, kw_only=True, frozen=True)
class CasesPolicy:
    state: Path
    cases: Mapping[str, str]
    missing: Mapping[str, str] = field(default_factory=dict)
    traced: Mapping[str, str] = field(default_factory=dict)

    def get_case_issues(self) -> Problems:
        unknown = (
            MissingCase(alias=alias, case_id=case_id, found=self.traced.get(alias))
            for alias, case_id in self.missing.items()
        )
        empty = () if self.cases else (EmptyCasesError(),)
        return (
            *empty,
            *get_alias_issues(self.cases),
            *(explain_missing_case(case, self.state) for case in unknown),
        )
