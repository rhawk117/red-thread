"""The report script of the weekly audit with a gh that only keeps notes."""

import os
from typing import TYPE_CHECKING

import pytest

from tests.plugin.security_report.audit import GH, SecurityAudit, skip_without_tools

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def security_audit(repository_root: Path, tmp_path: Path) -> SecurityAudit:
    skip_without_tools()
    programs = tmp_path.joinpath('bin')
    programs.mkdir()
    gh = programs.joinpath('gh')
    gh.write_text(GH, encoding='utf-8')
    gh.chmod(0o755)
    calls = tmp_path.joinpath('calls')
    calls.touch()
    issues = tmp_path.joinpath('issues.json')
    environment = {
        **os.environ,
        'PATH': os.pathsep.join((str(programs), os.environ['PATH'])),
        'GH_CALLS': str(calls),
        'GH_ISSUES': str(issues),
        'GITHUB_SERVER_URL': 'https://github.example',
        'GITHUB_REPOSITORY': 'owner/repo',
        'GITHUB_RUN_ID': '1',
        'GITHUB_SHA': 'a' * 40,
        'GITHUB_STEP_SUMMARY': str(tmp_path.joinpath('summary.md')),
        'RUNNER_TEMP': str(tmp_path),
        'NO_COLOR': '1',
    }
    return SecurityAudit(root=repository_root, calls=calls, issues=issues, environment=environment)
