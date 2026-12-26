"""What makes the finding ids of a text sound: each written in full and a finding of its case."""

from dataclasses import dataclass
from itertools import chain
from typing import TYPE_CHECKING

from red_thread_plans.domain import CHANGES, find_cited_finding_ids, find_section
from red_thread_plans.errors import RetiredFindingError
from red_thread_plans.finding_ids import get_promise_id_issues, get_shorthand_issues
from red_thread_plans.policy.grounds import find_alias

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from red_thread_core.lines import Line

    from red_thread_plans.domain import Section
    from red_thread_plans.errors import PlanError
    from red_thread_plans.policy.grounds import Grounds
    from red_thread_plans.policy.problems import Problems


def drop_retired(problems: Iterable[PlanError]) -> Problems:
    return tuple(problem for problem in problems if not isinstance(problem, RetiredFindingError))


def allow_history(problems: Iterable[PlanError], sections: Iterable[Section]) -> Problems:
    changes = find_section(sections, CHANGES)
    lines = () if changes is None else changes.lines
    history = {line.number for line in lines}
    return tuple(
        problem
        for problem in problems
        if not (isinstance(problem, RetiredFindingError) and problem.line in history)
    )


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

    def get_cited_issues(self, lines: tuple[Line, ...]) -> Problems:
        return tuple(chain.from_iterable(map(self.get_line_issues, lines)))

    def get_text_issues(self, lines: tuple[Line, ...]) -> Problems:
        return (*get_shorthand_issues(lines), *self.get_cited_issues(lines))

    def get_reason_issues(self, lines: tuple[Line, ...]) -> Problems:
        return (*get_promise_id_issues(lines), *self.get_cited_issues(lines))

    def get_promise_issues(self, lines: tuple[Line, ...]) -> Problems:
        rested_on = map(self.get_resting_issues, lines)
        return (*get_promise_id_issues(lines), *chain.from_iterable(rested_on))
