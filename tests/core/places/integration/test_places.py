"""make_absolute: a path is made absolute and tidy, and a link in it is kept."""

from pathlib import Path

from red_thread_core.places import make_absolute


def test_a_link_in_the_path_is_kept(tmp_path: Path) -> None:
    tmp_path.joinpath('elsewhere').mkdir()
    link = tmp_path.joinpath('.red-thread')
    link.symlink_to(tmp_path.joinpath('elsewhere'), target_is_directory=True)

    assert make_absolute(link.joinpath('case')) == link.joinpath('case')


def test_a_relative_path_starts_at_the_working_directory_and_loses_its_dots() -> None:
    assert make_absolute(Path('repo', '..', '.', 'case')) == Path.cwd().joinpath('case')
