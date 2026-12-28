"""bin/redthread-brief from outside the plugin: a child process that finds gh on the PATH."""

import os
from typing import TYPE_CHECKING

import pytest

from tests.casefile.launcher.children import ChildRunner
from tests.casefile.launcher.launcher import TARGET, Launcher, list_tree
from tests.casefile.ledger.builders import KNOWN
from tests.plans.briefs.builders import write_brief_file
from tests.plans.commands.records import ACCEPTED, DECISION, LIT, edit_record, write_plan
from tests.plans.issues.hub import FakeHub

if TYPE_CHECKING:
    from pathlib import Path


class TestBriefScript:
    @pytest.fixture
    def hub(self, tmp_path: Path) -> FakeHub:
        return FakeHub(directory=tmp_path.joinpath('hub')).install()

    @pytest.fixture
    def builder(self, launcher: Launcher, hub: FakeHub) -> Launcher:
        path = os.pathsep.join((str(hub.directory), launcher.environment['PATH']))
        environment = {**launcher.environment, 'PATH': path}
        return Launcher(plugin=launcher.plugin, git=launcher.git, environment=environment)

    @pytest.fixture
    def issue(self, builder: Launcher, hub: FakeHub) -> str:
        case = builder.init()
        builder.write(case, KNOWN, DECISION)
        plan = builder.init_plan(case)
        write_plan(plan)
        edit_record(plan, ACCEPTED, LIT)
        printed = builder.run_plan('publish', '--plan', str(plan))
        (url,) = hub.run_printed(ChildRunner(cwd=hub.directory), printed.out)
        return url

    def test_a_ticket_is_pulled_cut_and_checked(self, builder: Launcher, issue: str) -> None:
        pulled = builder.run_brief('pull', '--issue', issue)
        ticket = pulled.out.splitlines()[0].rpartition(' into ')[2]
        added = builder.run_brief('add', '--ticket', ticket, '--title', 'Count each attempt')
        created = added.out.strip().removeprefix('created ')
        write_brief_file(builder.git.root.joinpath(created))

        checked = builder.run_brief('check', '--ticket', ticket)

        assert f'"{TARGET}"' in pulled.out
        assert (checked.code, checked.err) == (0, '')
        assert checked.out.endswith('1. T1 (no agent yet, changes no file)\n')

    def test_a_refusal_keeps_its_exit_code_and_its_reason(self, launcher: Launcher) -> None:
        refused = launcher.run_brief('pull', '--issue', 'none')

        assert (refused.code, refused.out) == (1, '')
        assert "redthread-brief: 'none' is not an issue" in refused.err

    def test_the_plugin_is_left_as_it_was(self, builder: Launcher, issue: str) -> None:
        builder.run_brief('pull', '--issue', issue)

        assert list_tree(builder.plugin.root) == list(builder.plugin.files)
