"""The page store contract against a directory on disk, and what lands on disk."""

from typing import TYPE_CHECKING

import pytest
from red_thread_core.errors import SymlinkedPageError
from red_thread_core.store import DirectoryPageStore

from tests.casefile.pagestore.page_store_suite import PageStoreContract

if TYPE_CHECKING:
    from pathlib import Path


class TestDirectoryPageStore(PageStoreContract):
    pass


class TestOnDisk:
    def test_the_returned_path_is_the_file_inside_the_directory(self, tmp_path: Path) -> None:
        store = DirectoryPageStore(directory=tmp_path.joinpath('case'))

        written = store.write('out/brief.md', 'x')

        assert written == tmp_path.joinpath('case', 'out', 'brief.md')
        assert written.read_text(encoding='utf-8') == 'x'

    def test_the_file_is_written_as_utf_8(self, tmp_path: Path) -> None:
        store = DirectoryPageStore(directory=tmp_path)
        text = 'caf\N{LATIN SMALL LETTER E WITH ACUTE} \N{EM DASH} \N{SNOWMAN}\n'

        written = store.write('board.html', text)

        assert written.read_bytes() == text.encode('utf-8')

    def test_the_directory_and_its_parents_are_created_on_the_first_write(
        self, tmp_path: Path
    ) -> None:
        directory = tmp_path.joinpath('deeper', 'still', 'case')
        assert not directory.exists()

        DirectoryPageStore(directory=directory).write('out/brief.md', 'x')

        assert directory.joinpath('out').is_dir()

    def test_existing_files_beside_the_page_are_left_alone(self, tmp_path: Path) -> None:
        tmp_path.joinpath('case.md').write_text('{}', encoding='utf-8')

        DirectoryPageStore(directory=tmp_path).write('out/brief.md', 'x')

        assert tmp_path.joinpath('case.md').read_text(encoding='utf-8') == '{}'


class TestLinks:
    @pytest.fixture
    def case(self, tmp_path: Path) -> Path:
        case = tmp_path.joinpath('case')
        case.mkdir()
        return case

    @pytest.fixture
    def outside(self, tmp_path: Path) -> Path:
        outside = tmp_path.joinpath('outside')
        outside.mkdir()
        outside.joinpath('brief.md').write_text('precious', encoding='utf-8')
        return outside

    def assert_refused_by_its_link(self, store: DirectoryPageStore, name: str, link: Path) -> None:
        with pytest.raises(SymlinkedPageError) as raised:
            store.write(name, 'x')

        assert raised.value.link == link
        assert str(link) in str(raised.value)

    def test_a_page_that_is_a_link_is_refused_and_its_target_kept(
        self, case: Path, outside: Path
    ) -> None:
        link = case.joinpath('board.html')
        link.symlink_to(outside.joinpath('brief.md'))

        self.assert_refused_by_its_link(DirectoryPageStore(directory=case), 'board.html', link)

        assert outside.joinpath('brief.md').read_text(encoding='utf-8') == 'precious'

    def test_a_link_to_nothing_is_refused_and_nothing_is_made(
        self, case: Path, outside: Path
    ) -> None:
        link = case.joinpath('board.html')
        link.symlink_to(outside.joinpath('gone.html'))

        self.assert_refused_by_its_link(DirectoryPageStore(directory=case), 'board.html', link)

        assert not outside.joinpath('gone.html').exists()

    def test_a_folder_that_is_a_link_is_refused_and_its_files_kept(
        self, case: Path, outside: Path
    ) -> None:
        link = case.joinpath('out')
        link.symlink_to(outside, target_is_directory=True)

        self.assert_refused_by_its_link(DirectoryPageStore(directory=case), 'out/brief.md', link)
        self.assert_refused_by_its_link(
            DirectoryPageStore(directory=case, home='out'), 'brief.md', link
        )

        assert outside.joinpath('brief.md').read_text(encoding='utf-8') == 'precious'

    def test_a_case_reached_through_a_link_is_written(self, case: Path, tmp_path: Path) -> None:
        linked = tmp_path.joinpath('linked')
        linked.symlink_to(case, target_is_directory=True)

        DirectoryPageStore(directory=linked).write('out/brief.md', 'x')

        assert case.joinpath('out', 'brief.md').read_text(encoding='utf-8') == 'x'
