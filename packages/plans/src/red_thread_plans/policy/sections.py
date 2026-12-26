"""What makes the headings of a plan or an epic sound: each known, there once, and written."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from red_thread_plans.domain import find_section
from red_thread_plans.errors import (
    EmptySectionError,
    MissingSectionError,
    RepeatedSectionError,
    StrayTextError,
    UnknownSectionError,
)

if TYPE_CHECKING:
    from red_thread_core.lines import Line

    from red_thread_plans.domain import Outline, Section
    from red_thread_plans.policy.problems import Problems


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
