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
EMPTY = {'issues': {}, 'pulls': [], 'branches': {}, 'defaultBranchRef': {'name': 'main'}}


class HubCommit(DTO, frozen=True, kw_only=True, gc=False):
    sha: str
    message: str
    date: str = '2026-12-01T08:00:00Z'

    @property
    def shown(self) -> dict[str, str]:
        headline, _, body = self.message.partition('\n\n')
        return {
            'oid': self.sha,
            'messageHeadline': headline,
            'messageBody': body,
            'authoredDate': self.date,
        }


class Pull(DTO, frozen=True, kw_only=True, gc=False):
    branch: str
    base: str
    state: str = 'MERGED'
    created_at: str = '2026-12-01T09:00:00Z'
    merged_at: str | None = '2026-12-01T10:00:00Z'
    closed_at: str | None = None
    merge: str | None = None
    is_draft: bool = False
    is_cross_repository: bool = False
    commits: tuple[HubCommit, ...] = ()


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
            'createdAt': pull.created_at,
            'closedAt': pull.closed_at or pull.merged_at,
            'mergedAt': pull.merged_at,
            'mergeCommit': None if pull.merge is None else {'oid': pull.merge},
            'isDraft': pull.is_draft,
            'isCrossRepository': pull.is_cross_repository,
            'commits': [commit.shown for commit in pull.commits],
        })
        self.state.write_text(json.dumps(hub), encoding='utf-8')

    def push(self, branch: str, *commits: HubCommit) -> None:
        hub = self.read()
        hub['branches'][branch] = [
            {'sha': commit.sha, 'message': commit.message, 'date': commit.date}
            for commit in commits
        ]
        self.state.write_text(json.dumps(hub), encoding='utf-8')

    def run_printed(self, runner: ChildRunner, printed: str) -> list[str]:
        commands = ([str(self.program), *rest] for _, *rest in list_commands(printed))
        return [self.run_command(runner, command) for command in commands]

    def run_command(self, runner: ChildRunner, command: Iterable[str]) -> str:
        finished = runner.run(*command)
        assert finished.code == 0, finished.err
        return finished.out.strip()
