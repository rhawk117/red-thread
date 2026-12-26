"""One frontmatter line whose key cannot hold its value, for the tests of a plan and of an epic."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from tests.plans.document.builders import edit_plan

if TYPE_CHECKING:
    import pytest


def find_key_line(text: str, key: str) -> str:
    return next(line for line in text.splitlines() if line.startswith(f'{key}:'))


@dataclass(slots=True, kw_only=True, frozen=True)
class FieldFault:
    name: str
    line: str
    fix: str
    marks: tuple[pytest.MarkDecorator, ...] = ()

    def spoil(self, text: str) -> str:
        key = self.line.partition(':')[0]
        return edit_plan(text, ((find_key_line(text, key), self.line),))
