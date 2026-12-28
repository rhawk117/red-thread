"""WorktreeBriefs: the briefs of a ticket and their event log, wherever its worktree is."""

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.briefs.schemas import write_brief
from red_thread_plans.packaged import load_brief_outline
from red_thread_plans.progress.domain import EVENT_FILE, BriefRecord
from red_thread_plans.progress.store import BriefRecords, WorktreeBriefs

from tests.casefile.ledger.git_repository import GitRepository
from tests.codec import JSON, YAML
from tests.plans.briefs.builders import create_brief
from tests.plans.document.builders import PLAN_ID
from tests.plans.progress.builders import create_event

if TYPE_CHECKING:
    from red_thread_plans.progress.domain import BriefEvent

HOME = Path('.red-thread/briefs', PLAN_ID)


@dataclass(slots=True, kw_only=True, frozen=True)
class BriefHome:
    repository: GitRepository

    def write(self, name: str, text: str) -> None:
        self.repository.write(str(HOME.joinpath(name)), text)

    def write_brief(self, name: str, title: str) -> None:
        frontmatter = create_brief(name, title=title).frontmatter
        self.write(f'{name}.md', write_brief(YAML, frontmatter, load_brief_outline()))

    def log(self, *events: BriefEvent) -> None:
        self.write(EVENT_FILE, ''.join(f'{JSON.encode_text(event)}\n' for event in events))


class TestWorktreeBriefs:
    @pytest.fixture
    def here(self, git_repository: GitRepository) -> BriefHome:
        return BriefHome(repository=git_repository)

    @pytest.fixture
    def elsewhere(self, git_repository: GitRepository, tmp_path: Path) -> BriefHome:
        root = tmp_path.joinpath('queue tree')
        git_repository.run('worktree', 'add', '--quiet', '-b', 'queue', str(root))
        return BriefHome(repository=GitRepository(root=root))

    @pytest.fixture
    def briefs(self, git_repository: GitRepository) -> WorktreeBriefs:
        return WorktreeBriefs(root=git_repository.root, git=git_repository.tree, codec=YAML)

    def test_they_are_brief_records(self, briefs: WorktreeBriefs) -> None:
        assert isinstance(briefs, BriefRecords)

    def test_a_ticket_without_briefs_has_an_empty_record(self, briefs: WorktreeBriefs) -> None:
        assert briefs.read(PLAN_ID) == BriefRecord()

    def test_the_briefs_of_another_worktree_are_read(
        self, elsewhere: BriefHome, briefs: WorktreeBriefs
    ) -> None:
        elsewhere.write_brief('T1', 'Count each attempt')
        elsewhere.write('ticket.md', 'the ticket')
        elsewhere.log(create_event('handed_out'))

        record = briefs.read(PLAN_ID)

        assert record.titles == {'T1': 'Count each attempt'}
        assert record.events == (create_event('handed_out'),)

    def test_the_logs_of_two_worktrees_are_read_in_order_of_time(
        self, here: BriefHome, elsewhere: BriefHome, briefs: WorktreeBriefs
    ) -> None:
        here.log(create_event('returned', 30))
        elsewhere.log(create_event('handed_out'), create_event('resumed', 40))

        events = briefs.read(PLAN_ID).events

        assert [event.event for event in events] == ['handed_out', 'returned', 'resumed']

    def test_a_line_that_cannot_be_read_is_passed_over(
        self, here: BriefHome, briefs: WorktreeBriefs
    ) -> None:
        good = JSON.encode_text(create_event('handed_out'))
        no_zone = good.replace('+00:00', '').replace('Z', '')
        here.write(
            EVENT_FILE, f'\n{{"at": \n{no_zone}\n{good}\n{good.replace("handed_out", "sold")}\n'
        )

        assert briefs.read(PLAN_ID).events == (create_event('handed_out'),)

    def test_a_brief_that_cannot_be_read_is_listed_without_a_title(
        self, here: BriefHome, briefs: WorktreeBriefs
    ) -> None:
        here.write('T2.md', 'no frontmatter')

        assert briefs.read(PLAN_ID).titles == {'T2': ''}

    def test_a_file_that_is_no_brief_is_left_out(
        self, here: BriefHome, briefs: WorktreeBriefs
    ) -> None:
        here.write('notes.md', 'a note')

        assert briefs.read(PLAN_ID).titles == {}
