"""FileSnapshotStore: the states of the last read, kept beside the epic between two commands."""

from typing import TYPE_CHECKING

import pytest
from red_thread_core.store import DirectoryPageStore
from red_thread_plans.progress.domain import SNAPSHOT_FILE, Snapshot
from red_thread_plans.progress.store import FileSnapshotStore, SnapshotStore

from tests.plans.progress.builders import NOW

if TYPE_CHECKING:
    from pathlib import Path

SNAPSHOT = Snapshot(read_at=NOW, states={'cap-attempts': 'in_review'})


class TestFileSnapshotStore:
    @pytest.fixture
    def store(self, tmp_path: Path) -> FileSnapshotStore:
        return FileSnapshotStore(directory=tmp_path, pages=DirectoryPageStore(directory=tmp_path))

    def test_a_snapshot_reads_back_as_it_was_written(self, store: FileSnapshotStore) -> None:
        store.write(SNAPSHOT)

        assert isinstance(store, SnapshotStore)
        assert store.read() == SNAPSHOT

    def test_before_the_first_read_there_is_none(self, store: FileSnapshotStore) -> None:
        assert store.read() is None

    def test_a_file_that_is_no_snapshot_counts_as_none(self, store: FileSnapshotStore) -> None:
        store.directory.joinpath(SNAPSHOT_FILE).write_text('{"states": 3}', encoding='utf-8')

        assert store.read() is None
