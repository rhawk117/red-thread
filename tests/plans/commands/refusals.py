"""What publish and close refuse before they ask GitHub: the edit, the command and the reason."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from tests.plans.commands.records import edit_record

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from tests.casefile.commands.cli import CliRun
    from tests.plans.commands.loop import CommandLine


@dataclass(slots=True, kw_only=True, frozen=True)
class Refusal:
    name: str
    command: str
    reason: str
    edits: tuple[tuple[str, str], ...] = ()
    marks: tuple[pytest.MarkDecorator, ...] = ()

    def ask(self, line: CommandLine, record: Path) -> CliRun:
        edit_record(record, *self.edits)
        return line.ask(self.command, record)
