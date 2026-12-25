"""A path is made absolute with its links kept, and placed under the .red-thread it names."""

from pathlib import Path

import pytest
from red_thread_core.places import find_placement, make_absolute

STATE = '.red-thread'


class TestMakeAbsolute:
    @pytest.fixture
    def link(self, tmp_path: Path) -> Path:
        tmp_path.joinpath('elsewhere').mkdir()
        link = tmp_path.joinpath(STATE)
        link.symlink_to(tmp_path.joinpath('elsewhere'), target_is_directory=True)
        return link

    def test_a_link_in_the_path_is_kept(self, link: Path) -> None:
        assert make_absolute(link.joinpath('case')) == link.joinpath('case')

    def test_a_relative_path_starts_at_the_working_directory_and_loses_its_dots(self) -> None:
        assert make_absolute(Path('repo', '..', '.', 'case')) == Path.cwd().joinpath('case')


class TestFindPlacement:
    @pytest.fixture
    def elsewhere(self, tmp_path: Path) -> Path:
        directory = tmp_path.joinpath('elsewhere')
        directory.joinpath('case').mkdir(parents=True)
        return directory

    @pytest.fixture
    def linked_state(self, tmp_path: Path, elsewhere: Path) -> Path:
        state = tmp_path.joinpath('linked', STATE)
        state.parent.mkdir()
        state.symlink_to(elsewhere, target_is_directory=True)
        return state

    @pytest.fixture
    def case(self, tmp_path: Path) -> Path:
        case = tmp_path.joinpath('repo', STATE, 'case')
        case.mkdir(parents=True)
        return case

    @pytest.fixture
    def linked_case(self, tmp_path: Path, case: Path) -> Path:
        link = tmp_path.joinpath('current-case')
        link.symlink_to(case, target_is_directory=True)
        return link

    def assert_placed(self, path: Path, spelling: Path, state: Path) -> None:
        placement = find_placement(path, STATE)

        assert placement is not None
        assert (placement.path, placement.state) == (spelling, state)
        assert placement.root == state.parent

    def test_a_linked_state_belongs_to_the_directory_that_holds_the_link(
        self, linked_state: Path
    ) -> None:
        case = linked_state.joinpath('case')

        self.assert_placed(case, case, linked_state)

    def test_a_link_of_another_name_is_followed_to_its_state(
        self, linked_case: Path, case: Path
    ) -> None:
        self.assert_placed(linked_case, case.resolve(), case.parent.resolve())

    def test_a_file_deeper_in_the_state_has_the_same_root(self, case: Path) -> None:
        file = case.joinpath('more', 'plan.md')

        self.assert_placed(file, file, case.parent)

    def test_the_state_nearest_to_the_path_is_the_one(self, case: Path) -> None:
        inner = case.joinpath('repo', STATE, 'case')

        self.assert_placed(inner, inner, inner.parent)

    @pytest.mark.usefixtures('linked_state')
    def test_a_path_that_names_no_state_has_no_place(self, elsewhere: Path) -> None:
        assert find_placement(elsewhere.joinpath('case'), STATE) is None
