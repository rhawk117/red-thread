"""A GitHub repository in one JSON file, behind a gh executable that a test can call."""

import json
import shlex
import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from red_thread_core.dto import DTO

from tests.plans.issues import fake_gh

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    from tests.casefile.launcher.children import ChildRunner

STEP_MARK = '   gh '
EMPTY = {'issues': {}, 'pulls': [], 'defaultBranchRef': {'name': 'main'}}


class Pull(DTO, frozen=True, kw_only=True, gc=False):
    branch: str
    base: str
    state: str = 'MERGED'
    merged_at: str | None = '2026-12-01T10:00:00Z'
    is_cross_repository: bool = False


def list_commands(printed: str) -> list[list[str]]:
    lines = (line for line in printed.splitlines() if line.startswith(STEP_MARK))
    return [shlex.split(line) for line in lines]


@dataclass(slots=True, kw_only=True, frozen=True)
class FakeHub:
    directory: Path

    @property
    def program(self) -> Path:
        return self.directory.joinpath('gh')

    @property
    def state(self) -> Path:
        return self.directory.joinpath('hub.json')

    def install(self) -> FakeHub:
        self.directory.mkdir(parents=True, exist_ok=True)
        self.state.write_text(json.dumps(EMPTY), encoding='utf-8')
        command = shlex.join((sys.executable, fake_gh.__file__, str(self.state)))
        self.program.write_text(f'#!/bin/sh\nexec {command} "$@"\n', encoding='utf-8')
        self.program.chmod(0o755)
        return self

    def read(self) -> dict[str, Any]:
        return json.loads(self.state.read_text(encoding='utf-8'))

    def find_issue(self, url: str) -> dict[str, Any]:
        return self.read()['issues'][url]

    def add_pull(self, pull: Pull) -> None:
        hub = self.read()
        number = len(hub['issues']) + len(hub['pulls']) + 1
        hub['pulls'].append({
            'url': f'{fake_gh.HOME}/pull/{number}',
            'state': pull.state,
            'headRefName': pull.branch,
            'baseRefName': pull.base,
            'mergedAt': pull.merged_at,
            'isCrossRepository': pull.is_cross_repository,
        })
        self.state.write_text(json.dumps(hub), encoding='utf-8')

    def run_printed(self, runner: ChildRunner, printed: str) -> list[str]:
        commands = ([str(self.program), *rest] for _, *rest in list_commands(printed))
        return [self.run_command(runner, command) for command in commands]

    def run_command(self, runner: ChildRunner, command: Iterable[str]) -> str:
        finished = runner.run(*command)
        assert finished.code == 0, finished.err
        return finished.out.strip()
