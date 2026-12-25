"""What makes a plan sound: its sections written, and every criterion resting on live findings."""

from dataclasses import dataclass, field
from itertools import chain
from typing import TYPE_CHECKING

from red_thread_plans.domain import (
    ACCEPTANCE,
    ALIAS,
    CHANGES,
    RESTING_KINDS,
    SETTLED,
    MissingCase,
    find_cited_finding_ids,
    find_section,
    find_state,
)
from red_thread_plans.errors import (
    CasePathError,
    EmptyCasesError,
    EmptySectionError,
    GroundlessCriterionError,
    MalformedAliasError,
    MissingSectionError,
    NoCriteriaError,
    PlanError,
    RepeatedSectionError,
    RetiredFindingError,
    StrayRiskError,
    StrayTextError,
    UnknownCaseError,
    UnknownCasePathError,
    UnknownFindingError,
    UnknownSectionError,
    UnlistedCaseError,
    UnsetLightsError,
    WrongFindingKindError,
)
from red_thread_plans.fields import (
    get_branch_problem,
    get_id_problem,
    get_issue_problem,
    get_title_problem,
)
from red_thread_plans.finding_ids import get_promise_id_issues, get_shorthand_issues
from red_thread_plans.policy.risks import RiskPolicy

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from pathlib import Path

    from red_thread_casefile.domain import CaseFinding, CaseLedger
    from red_thread_core.lines import Line

    from red_thread_plans.domain import (
        Criterion,
        Frontmatter,
        Outline,
        PlanDocument,
        Section,
    )

type Problems = tuple[PlanError, ...]


@dataclass(slots=True, kw_only=True, frozen=True)
class Grounds:
    live: Mapping[str, CaseFinding] = field(default_factory=dict)
    known: frozenset[str] = frozenset()
    aliases: frozenset[str] = frozenset()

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


def find_alias(finding_id: str) -> str:
    return finding_id.partition('.')[0]


def drop_retired(problems: Iterable[PlanError]) -> Problems:
    return tuple(problem for problem in problems if not isinstance(problem, RetiredFindingError))


def allow_history(problems: Iterable[PlanError], sections: Iterable[Section]) -> Problems:
    changes = find_section(sections, CHANGES)
    history = {line.number for line in (() if changes is None else changes.lines)}
    return tuple(
        problem
        for problem in problems
        if not (isinstance(problem, RetiredFindingError) and problem.line in history)
    )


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
class CitationPolicy:
    grounds: Grounds
    cases: Mapping[str, str]
    missing: Mapping[str, str]
    allows_retired: bool = False

    def list_problems(self, found: Iterable[PlanError | None]) -> Problems:
        problems = tuple(filter(None, found))
        return drop_retired(problems) if self.allows_retired else problems

    def find_checkable_ids(self, line: Line) -> tuple[str, ...]:
        cited = find_cited_finding_ids(line) if self.cases else ()
        return tuple(
            finding_id for finding_id in cited if find_alias(finding_id) not in self.missing
        )

    def get_line_issues(self, line: Line) -> Problems:
        return self.list_problems(
            self.grounds.get_finding_id_problem(line.number, finding_id)
            for finding_id in self.find_checkable_ids(line)
        )

    def get_resting_issues(self, line: Line) -> Problems:
        return self.list_problems(
            self.grounds.get_resting_problem(line.number, finding_id)
            for finding_id in self.find_checkable_ids(line)
        )


@dataclass(slots=True, kw_only=True, frozen=True)
class SectionPolicy:
    sections: tuple[Section, ...]
    outline: Outline
    stray: Line | None = None

    def get_stray_problem(self) -> StrayTextError | None:
        return None if self.stray is None else StrayTextError(line=self.stray.number)

    def get_section_problem(self, title: str) -> MissingSectionError | EmptySectionError | None:
        section = find_section(self.sections, title)
        if section is None:
            return MissingSectionError(title=title)

        if title in self.outline.required and section.is_empty:
            return EmptySectionError(title=title, line=section.number)

        return None

    def get_heading_problem(
        self, section: Section
    ) -> UnknownSectionError | RepeatedSectionError | None:
        known = self.outline.sections
        if section.title not in known:
            return UnknownSectionError(title=section.title, line=section.number, known=known)

        if section is not find_section(self.sections, section.title):
            return RepeatedSectionError(title=section.title, line=section.number)

        return None

    def get_section_issues(self) -> Problems:
        held = map(self.get_section_problem, self.outline.sections)
        headed = map(self.get_heading_problem, self.sections)
        return tuple(filter(None, (self.get_stray_problem(), *held, *headed)))


def get_lights_problem(frontmatter: Frontmatter) -> UnsetLightsError | None:
    if frontmatter.status in SETTLED and frontmatter.lights is None:
        return UnsetLightsError(status=frontmatter.status)
    return None


def is_branch_named_by_id(frontmatter: Frontmatter) -> bool:
    if frontmatter.branch is not None or frontmatter.status not in SETTLED:
        return False
    return get_branch_problem('branch', frontmatter.id) is None


@dataclass(slots=True, kw_only=True, frozen=True)
class PlanPolicy:
    path: Path
    document: PlanDocument
    grounds: Grounds
    outline: Outline
    missing: Mapping[str, str] = field(default_factory=dict)
    traced: Mapping[str, str] = field(default_factory=dict)
    allows_retired: bool = False

    @property
    def citations(self) -> CitationPolicy:
        frontmatter = self.document.frontmatter
        return CitationPolicy(
            grounds=self.grounds,
            cases=frontmatter.cases,
            missing=self.missing,
            allows_retired=self.allows_retired or frontmatter.status == 'done',
        )

    def get_frontmatter_issues(self) -> Problems:
        frontmatter = self.document.frontmatter
        branch, home = frontmatter.branch, self.path.parent.name
        state = find_state(self.path)
        unknown = (
            MissingCase(alias=alias, case_id=case_id, found=self.traced.get(alias))
            for alias, case_id in self.missing.items()
        )
        found = (
            get_id_problem(frontmatter.id, home, names_branch=is_branch_named_by_id(frontmatter)),
            get_title_problem(frontmatter.title),
            None if frontmatter.cases else EmptyCasesError(),
            *get_alias_issues(frontmatter.cases),
            *(explain_missing_case(case, state) for case in unknown),
            get_lights_problem(frontmatter),
            None if branch is None else get_branch_problem('branch', branch),
            get_issue_problem(frontmatter.issue),
        )
        return tuple(filter(None, found))

    def get_criteria_problem(self) -> NoCriteriaError | None:
        acceptance = self.document.find_section(ACCEPTANCE)
        if acceptance is None or acceptance.is_empty or self.document.criteria:
            return None
        return NoCriteriaError(line=acceptance.number)

    def get_section_issues(self) -> Problems:
        document = self.document
        policy = SectionPolicy(
            sections=document.sections, outline=self.outline, stray=document.stray
        )
        return (*policy.get_section_issues(), *filter(None, (self.get_criteria_problem(),)))

    def get_criterion_issues(self, criterion: Criterion) -> Problems:
        if not criterion.finding_ids:
            return (GroundlessCriterionError(line=criterion.number),)

        return tuple(chain.from_iterable(map(self.citations.get_resting_issues, criterion.lines)))

    def get_finding_id_issues(self) -> Problems:
        criteria = self.document.criteria
        read = {line.number for criterion in criteria for line in criterion.lines}
        others = tuple(line for line in self.document.lines if line.number not in read)
        promised = (get_promise_id_issues(criterion.lines) for criterion in criteria)
        cited = map(self.citations.get_line_issues, others)
        checked = (*cited, *map(self.get_criterion_issues, criteria))
        kept = allow_history(chain.from_iterable(checked), self.document.sections)
        return (*get_shorthand_issues(others), *chain.from_iterable(promised), *kept)

    def get_risk_issues(self) -> Problems:
        task_numbers = self.document.task_numbers
        risks = self.document.risks
        names = [risk.name for risk in risks]
        policies = (
            RiskPolicy(risk=risk, task_numbers=task_numbers, taken=frozenset(names[:index]))
            for index, risk in enumerate(risks)
        )
        stray = (StrayRiskError(line=line.number) for line in self.document.stray_risk_lines)
        return (*stray, *filter(None, (policy.get_risk_problem() for policy in policies)))

    def get_plan_issues(self) -> Problems:
        return (
            *self.get_frontmatter_issues(),
            *self.get_section_issues(),
            *self.get_finding_id_issues(),
            *self.get_risk_issues(),
        )
