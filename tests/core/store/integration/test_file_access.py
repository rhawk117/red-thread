"""A file the system refuses to read or write is reported in one line that names its path."""

from typing import TYPE_CHECKING

import pytest
from red_thread_core.errors import FileAccessError
from red_thread_core.store import DirectoryPageStore, create_exclusive, read_document

if TYPE_CHECKING:
    from pathlib import Path


class TestFileAccess:
    @pytest.fixture
    def below_a_file(self, tmp_path: Path) -> Path:
        tmp_path.joinpath('tickets').write_text('', encoding='utf-8')
        return tmp_path.joinpath('tickets', 'plan.md')

    @pytest.fixture
    def marked(self, tmp_path: Path) -> Path:
        path = tmp_path.joinpath('plan.md')
        path.write_text('---\n', encoding='utf-8-sig')
        return path

    def assert_names_the_path(self, error: FileAccessError, path: Path) -> None:
        assert error.path == path
        assert str(error) == f'{path} cannot be {error.access}: {error.reason}'
        assert '\n' not in str(error)

    def test_a_new_file_that_cannot_be_written_is_named(self, below_a_file: Path) -> None:
        with pytest.raises(FileAccessError) as raised:
            create_exclusive(below_a_file, 'x')

        self.assert_names_the_path(raised.value, below_a_file)
        assert raised.value.access == 'written'

    def test_a_page_that_cannot_be_written_is_named(self, below_a_file: Path) -> None:
        store = DirectoryPageStore(directory=below_a_file.parent)

        with pytest.raises(FileAccessError) as raised:
            store.write('plan.md', 'x')

        self.assert_names_the_path(raised.value, below_a_file)

    def test_a_document_that_cannot_be_read_is_named(self, tmp_path: Path) -> None:
        with pytest.raises(FileAccessError) as raised:
            read_document(tmp_path)

        self.assert_names_the_path(raised.value, tmp_path)
        assert raised.value.access == 'read'

    def test_a_byte_order_mark_is_not_part_of_the_text(self, marked: Path) -> None:
        assert read_document(marked) == '---\n'
