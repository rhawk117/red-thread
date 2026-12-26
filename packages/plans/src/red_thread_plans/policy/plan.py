"""What makes a plan sound: its sections written, and every criterion resting on live findings."""

from dataclasses import dataclass, field
from itertools import chain
from typing import TYPE_CHECKING

from red_thread_plans.domain import ACCEPTANCE, SETTLED, find_state
from red_thread_plans.errors import (
    GroundlessCriterionError,
    NoCriteriaError,
    StrayRiskError,
    UnsetLightsError,
)
from red_thread_plans.fields import (
    get_branch_problem,
    get_id_problem,
    get_issue_problem,
    get_title_problem,
)
from red_thread_plans.policy.cases import CasesPolicy
from red_thread_plans.policy.citations import CitationPolicy, allow_history
from red_thread_plans.policy.risks import RiskPolicy
from red_thread_plans.policy.sections import SectionPolicy

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from red_thread_plans.domain import Criterion, Frontmatter, Outline, PlanDocument
    from red_thread_plans.policy.grounds import Grounds
    from red_thread_plans.policy.problems import Problems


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
            allows_retired=self.allows_retired or frontmatter.is_done,
        )

    @property
    def cases(self) -> CasesPolicy:
        return CasesPolicy(
            state=find_state(self.path),
            cases=self.document.frontmatter.cases,
            missing=self.missing,
            traced=self.traced,
        )

    def get_frontmatter_issues(self) -> Problems:
        frontmatter = self.document.frontmatter
        branch, home = frontmatter.branch, self.path.parent.name
        branch_problem = None if branch is None else get_branch_problem('branch', branch)
        found = (
            get_id_problem(frontmatter.id, home, names_branch=is_branch_named_by_id(frontmatter)),
            get_title_problem(frontmatter.title),
            *self.cases.get_case_issues(),
            get_lights_problem(frontmatter),
            branch_problem,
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
        promised = self.citations.get_promise_issues(criterion.lines)
        if criterion.finding_ids:
            return promised

        return (GroundlessCriterionError(line=criterion.number), *promised)

    def get_finding_id_issues(self) -> Problems:
        criteria = self.document.criteria
        read = {line.number for criterion in criteria for line in criterion.lines}
        others = tuple(line for line in self.document.lines if line.number not in read)
        promised = chain.from_iterable(map(self.get_criterion_issues, criteria))
        found = (*self.citations.get_text_issues(others), *promised)
        return allow_history(found, self.document.sections)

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
