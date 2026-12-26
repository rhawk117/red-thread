"""The weekly audit's report script, run in this repository beside a gh that only keeps notes."""

import shutil
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from tests.casefile.launcher.children import ChildRunner
from tests.codec import JSON

if TYPE_CHECKING:
    from pathlib import Path

REQUIRED_TOOLS = ('bash', 'git', 'jq')
TITLE = '[SECURITY] Weekly Supply Chain Audit Failed'
WORKFLOW_AUTHORS = ('app/github-actions', 'github-actions[bot]')
GH = """#!/bin/sh
case "$1 $2" in
  'run download') exit 1 ;;
  'issue list') ;;
  *) printf '%s\\n' "$*" >>"$GH_CALLS" && exit 0 ;;
esac
while [ $# -gt 1 ]; do
  if [ "$1" = --jq ]; then filter=$2; fi
  shift
done
jq -r "${filter:-.}" "$GH_ISSUES"
"""


def create_issue(number: int, author: str, title: str = TITLE) -> dict[str, object]:
    return {'number': number, 'title': title, 'author': {'login': author}}


@dataclass(slots=True, kw_only=True, frozen=True)
class SecurityAudit:
    root: Path
    calls: Path
    issues: Path
    environment: dict[str, str]

    def report(self, result: str, *issues: dict[str, object]) -> list[str]:
        self.issues.write_text(JSON.encode_text(list(issues)), encoding='utf-8')
        script = self.root.joinpath('.github', 'scripts', 'report-security.sh')
        runner = ChildRunner(cwd=self.root, env={**self.environment, 'AUDIT_RESULT': result})
        finished = runner.run('bash', str(script))
        assert finished.code == 0, finished.err
        return self.calls.read_text(encoding='utf-8').splitlines()


def skip_without_tools() -> None:
    missing = [tool for tool in REQUIRED_TOOLS if shutil.which(tool) is None]
    if missing:
        pytest.skip(f'the report script needs {", ".join(missing)}')
