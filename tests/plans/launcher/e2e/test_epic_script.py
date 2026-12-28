"""bin/redthread-epic from outside the plugin: a child process that finds gh on the PATH."""

import os
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.issues.views import HELD
from red_thread_plans.progress.domain import STATUS_PAGE

from tests.casefile.launcher.children import ChildRunner
from tests.casefile.launcher.launcher import TARGET, Launcher, list_tree
from tests.casefile.ledger.builders import KNOWN
from tests.plans.commands.records import ACCEPTED, BOTTOM, DECISION, edit_record, write_issue
from tests.plans.epics.builders import create_fields, fill_epic
from tests.plans.issues.hub import FakeHub

if TYPE_CHECKING:
    from pathlib import Path


class TestEpicScript:
    @pytest.fixture
    def hub(self, tmp_path: Path) -> FakeHub:
        return FakeHub(directory=tmp_path.joinpath('hub')).install()

    @pytest.fixture
    def publisher(self, launcher: Launcher, hub: FakeHub) -> Launcher:
        path = os.pathsep.join((str(hub.directory), launcher.environment['PATH']))
        environment = {**launcher.environment, 'PATH': path}
        return Launcher(plugin=launcher.plugin, git=launcher.git, environment=environment)

    @pytest.fixture
    def epic(self, launcher: Launcher) -> Path:
        case = launcher.init()
        launcher.write(case, KNOWN, DECISION)
        return launcher.init_epic(case)

    @pytest.fixture
    def written(self, epic: Path) -> Path:
        text = fill_epic(epic.read_text(encoding='utf-8'), {BOTTOM: create_fields()})
        epic.write_text(text, encoding='utf-8')
        edit_record(epic, ACCEPTED)
        return epic

    def carry_out(self, hub: FakeHub, epic: Path, printed: str) -> str:
        (url,) = hub.run_printed(ChildRunner(cwd=hub.directory), printed)
        write_issue(epic, url)
        return url

    def test_a_written_epic_passes_its_check(self, launcher: Launcher, written: Path) -> None:
        finished = launcher.run_epic('check', '--epic', str(written))

        assert finished.code == 0, finished.err
        assert finished.out.startswith(f'checked {written}: ')
        assert finished.out.endswith(f'- queue: {BOTTOM}\n')

    def test_a_fresh_epic_keeps_its_exit_code_and_its_reason(
        self, launcher: Launcher, epic: Path
    ) -> None:
        finished = launcher.run_epic('check', '--epic', str(epic))

        assert (finished.code, finished.out) == (1, '')
        assert finished.err.startswith('redthread-epic: the epic is not sound')

    def test_publish_reads_the_issue_it_created_through_the_gh_on_the_path(
        self, publisher: Launcher, hub: FakeHub, written: Path
    ) -> None:
        printed = publisher.run_epic('publish', '--epic', str(written))
        url = self.carry_out(hub, written, printed.out)

        settled = publisher.run_epic('publish', '--epic', str(written))

        assert (settled.code, settled.err) == (0, '')
        assert settled.out.startswith(HELD)
        assert hub.find_issue(url)['title'] == TARGET

    def test_status_reads_github_through_the_gh_on_the_path_and_writes_its_page(
        self, publisher: Launcher, written: Path
    ) -> None:
        finished = publisher.run_epic('status', '--epic', str(written))

        page = written.with_name(STATUS_PAGE)
        assert (finished.code, finished.err) == (0, '')
        assert finished.out.startswith(f'wrote {page}\n')
        assert f'| {BOTTOM} | being planned |' in finished.out
        assert page.is_file()

    def test_the_plugin_is_left_as_it_was(self, publisher: Launcher, written: Path) -> None:
        publisher.run_epic('check', '--epic', str(written))
        publisher.run_epic('publish', '--epic', str(written))
        publisher.run_epic('status', '--epic', str(written))

        assert list_tree(publisher.plugin.root) == list(publisher.plugin.files)
