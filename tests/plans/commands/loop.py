"""The publishing loop as an owner goes round it: run what was printed, record it, ask again."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from tests.plans.commands.records import write_issue
from tests.plans.issues.hub import list_commands

if TYPE_CHECKING:
    from collections.abc import Mapping

    from tests.casefile.commands.cli import CliRun
    from tests.casefile.launcher.children import ChildRunner
    from tests.plans.issues.hub import FakeHub

PURPOSE = re.compile(r'\d+\. .+')
RECORD_MARK = 'write the URL it prints as issue in '
ROUND_LIMIT = 6


@runtime_checkable
class CommandLine(Protocol):
    def ask(self, command: str, path: Path, /) -> CliRun: ...


def list_purposes(printed: str) -> list[str]:
    return [line for line in printed.splitlines() if PURPOSE.fullmatch(line)]


def find_changed(before: Mapping[str, object], after: Mapping[str, object]) -> list[str]:
    return [url for url, issue in after.items() if before.get(url) != issue]


@dataclass(slots=True, kw_only=True, frozen=True)
class PublishingLoop:
    line: CommandLine
    hub: FakeHub
    runner: ChildRunner
    path: Path

    def ask(self, command: str) -> str:
        result = self.line.ask(command, self.path)
        assert result.code == 0, result.err
        return result.out

    def carry_out(self, printed: str) -> None:
        answers = self.hub.run_printed(self.runner, printed)
        for purpose, answer in zip(list_purposes(printed), answers, strict=True):
            _, mark, record = purpose.partition(RECORD_MARK)
            if mark:
                write_issue(Path(record), answer)

    def settle(self, command: str) -> tuple[str, ...]:
        report = self.ask(command)
        reports = [report]
        while list_commands(report) and len(reports) < ROUND_LIMIT:
            self.carry_out(report)
            report = self.ask(command)
            reports.append(report)
        assert not list_commands(report), report
        return tuple(reports)
