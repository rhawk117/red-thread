"""The faults in a plan's headings, and in the text that stands outside every section."""

from typing import TYPE_CHECKING

from red_thread_plans.errors.base import PlanError

if TYPE_CHECKING:
    from collections.abc import Sequence


class StrayTextError(PlanError):
    def __init__(self, *, line: int) -> None:
        self.line = line
        super().__init__(
            f'line {line}: this text stands above the first "## " heading, where only the "# "'
            ' title belongs, so nothing reads it. Move it under Intent or another section.'
        )


class UnknownSectionError(PlanError):
    def __init__(self, *, title: str, line: int, known: Sequence[str]) -> None:
        self.title = title
        self.line = line
        listed = ', '.join(known)
        super().__init__(
            f'line {line}: "## {title}" is not a section of this file, so nothing reads it. Move'
            f' its text into one of these, under "### " if it needs a heading: {listed}.'
        )


class RepeatedSectionError(PlanError):
    def __init__(self, *, title: str, line: int) -> None:
        self.title = title
        self.line = line
        super().__init__(
            f'line {line}: "## {title}" is there twice, and only the first is read. Merge the two.'
        )


class MissingSectionError(PlanError):
    def __init__(self, *, title: str) -> None:
        self.title = title
        super().__init__(f'there is no "## {title}" section. Put the heading back.')


class EmptySectionError(PlanError):
    def __init__(self, *, title: str, line: int) -> None:
        self.title = title
        self.line = line
        super().__init__(f'line {line}: "## {title}" is empty. Write it before checking.')
