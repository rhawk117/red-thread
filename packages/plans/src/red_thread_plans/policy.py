"""What makes a plan sound: its sections written, and every criterion resting on live findings."""

from dataclasses import dataclass, field
from itertools import chain
from typing import TYPE_CHECKING

from red_thread_plans.domain import (
    ACCEPTANCE,
    RESTING_KINDS,
    SETTLED,
    find_cited_finding_ids,
    find_section,
)
from red_thread_plans.errors import (
    EmptySectionError,
    GroundlessCriterionError,
    IncompleteRiskError,
    MalformedRiskTasksError,
    MissingSectionError,
    NoCasesError,
    NoCriteriaError,
    PlanError,
    RepeatedRiskError,
    RepeatedSectionError,
    RetiredFindingError,
    StrayRiskError,
    UnknownCaseError,
    UnknownFindingError,
    UnknownHandlingError,
    UnknownRiskTaskError,
    UnknownSectionError,
    UnsetLightsError,
    WrongFindingKindError,
)
from red_thread_plans.fields import get_branch_problem, get_issue_problem, get_title_problem

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from red_thread_casefile.domain import CaseFinding, CaseLedger
    from red_thread_core.lines import Line

    from red_thread_plans.domain import (
        Criterion,
        Frontmatter,
        Outline,
        PlanDocument,
        Risk,
        Section,
    )

type Problems = tuple[PlanError, ...]


@dataclass(slots=True, kw_only=True, frozen=True)
class Grounds:
    live: Mapping[str, CaseFinding] = field(default_factory=dict)
    known: frozenset[str] = frozenset()

    def get_finding_id_problem(self, line: int, finding_id: str) -> PlanError | None:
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
    return Grounds(live=live, known=known)


def find_alias(finding_id: str) -> str:
    return finding_id.partition('.')[0]


def drop_retired(problems: Iterable[PlanError]) -> Problems:
    return tuple(problem for problem in problems if not isinstance(problem, RetiredFindingError))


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
        return tuple(filter(None, (*held, *map(self.get_heading_problem, self.sections))))


@dataclass(slots=True, kw_only=True, frozen=True)
class RiskPolicy:
    risk: Risk
    task_numbers: frozenset[int]
    taken: frozenset[str] = frozenset()

    def get_risk_problem(self) -> PlanError | None:
        if self.risk.name in self.taken:
            return RepeatedRiskError(risk=self.risk)

        if self.risk.missing:
            return IncompleteRiskError(risk=self.risk)

        if not self.risk.has_known_handling:
            return UnknownHandlingError(risk=self.risk)

        return self.get_tasks_problem()

    def get_tasks_problem(self) -> MalformedRiskTasksError | UnknownRiskTaskError | None:
        if not self.risk.has_task_list:
            return MalformedRiskTasksError(risk=self.risk)

        unknown = next((task for task in self.risk.tasks if task not in self.task_numbers), None)
        if unknown is not None:
            return UnknownRiskTaskError(risk=self.risk, task=unknown)

        return None


def get_lights_problem(frontmatter: Frontmatter) -> UnsetLightsError | None:
    if frontmatter.status in SETTLED and frontmatter.lights is None:
        return UnsetLightsError(status=frontmatter.status)
    return None


@dataclass(slots=True, kw_only=True, frozen=True)
class PlanPolicy:
    document: PlanDocument
    grounds: Grounds
    outline: Outline
    missing: Mapping[str, str] = field(default_factory=dict)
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
        unknown = (
            UnknownCaseError(alias=alias, case_id=case_id)
            for alias, case_id in self.missing.items()
        )
        found = (
            get_title_problem(frontmatter.title),
            None if frontmatter.cases else NoCasesError(),
            *unknown,
            get_lights_problem(frontmatter),
            get_branch_problem('branch', frontmatter.work_branch),
            get_issue_problem(frontmatter.issue),
        )
        return tuple(filter(None, found))

    def get_criteria_problem(self) -> NoCriteriaError | None:
        acceptance = self.document.find_section(ACCEPTANCE)
        if acceptance is None or acceptance.is_empty or self.document.criteria:
            return None
        return NoCriteriaError(line=acceptance.number)

    def get_section_issues(self) -> Problems:
        policy = SectionPolicy(sections=self.document.sections, outline=self.outline)
        return (*policy.get_section_issues(), *filter(None, (self.get_criteria_problem(),)))

    def get_criterion_issues(self, criterion: Criterion) -> Problems:
        if not criterion.finding_ids:
            return (GroundlessCriterionError(line=criterion.number),)

        return tuple(chain.from_iterable(map(self.citations.get_resting_issues, criterion.lines)))

    def get_finding_id_issues(self) -> Problems:
        criteria = self.document.criteria
        read = {line.number for criterion in criteria for line in criterion.lines}
        others = (line for line in self.document.lines if line.number not in read)
        cited = map(self.citations.get_line_issues, others)
        return tuple(chain.from_iterable((*cited, *map(self.get_criterion_issues, criteria))))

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
