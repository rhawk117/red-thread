"""Owned globs agree with full_match: where two of them meet, and whether one holds another."""

from pathlib import PurePosixPath
from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from red_thread_plans.globs import (
    find_shared_path,
    holds_path,
    list_directories,
    mark_directory,
)

from tests.plans.epics.strategies import (
    DOT_NAMES,
    glob_modes,
    glob_path,
    matches_owned,
    owned_globs,
    paths,
)

if TYPE_CHECKING:
    from tests.plans.epics.strategies import GlobMode


def is_plain_path(path: str) -> bool:
    parts = path.split('/')
    return all(parts) and not DOT_NAMES.intersection(parts)


def wider_path_cases() -> pytest.MarkDecorator:
    pairs = {
        'directory-and-a-pattern-in-it': ('src/jobs/', 'src/jobs/*.py'),
        'directory-and-one-below-it': ('src/', 'src/jobs/'),
        'deep-pattern-and-a-directory': ('src/**/*.py', 'src/a/*.py'),
        'deep-star-and-a-directory': ('src/**/*', 'src/jobs/'),
        'deep-star-of-the-root': ('**/*', 'src/**'),
    }
    params = [pytest.param(outer, inner, id=name) for name, (outer, inner) in pairs.items()]
    return pytest.mark.parametrize(('outer', 'inner'), params)


@given(left=owned_globs, right=owned_globs)
@example(left='*.py', right='src/**')
@example(left='src/**', right='src/core/*.py')
@example(left='*', right='.*')
@example(left='a/**', right='a')
def test_a_shared_path_matches_both_globs_and_is_a_plain_path(left: str, right: str) -> None:
    shared = find_shared_path(left, right)

    assert shared is None or matches_owned(shared, left)
    assert shared is None or matches_owned(shared, right)
    assert shared is None or is_plain_path(shared)


@given(path=paths, left=owned_globs, right=owned_globs)
def test_a_path_both_globs_match_means_a_shared_path_is_found(
    path: str, left: str, right: str
) -> None:
    both = matches_owned(path, left) and matches_owned(path, right)

    assert not both or find_shared_path(left, right) is not None


@pytest.mark.regression
@given(path=paths, left_modes=glob_modes, right_modes=glob_modes)
@example(path='a/b', left_modes=['dir'] * 4, right_modes=['keep', 'star', 'keep', 'keep'])
@example(path='.a', left_modes=['star'] * 4, right_modes=['any'] * 4)
@example(path='a', left_modes=['skip'] * 4, right_modes=['deep'] * 4)
def test_two_globs_cut_from_one_path_share_a_path(
    path: str, left_modes: list[GlobMode], right_modes: list[GlobMode]
) -> None:
    left = glob_path(path, left_modes)
    right = glob_path(path, right_modes)

    assert matches_owned(path, left)
    assert matches_owned(path, right)
    assert find_shared_path(left, right) is not None


@given(left=owned_globs, right=owned_globs)
def test_sharing_a_path_is_symmetric(left: str, right: str) -> None:
    assert (find_shared_path(left, right) is None) == (find_shared_path(right, left) is None)


@pytest.mark.regression
@given(path=paths, below=paths)
@example(path='docs', below='guide/use.md')
def test_a_path_without_a_wildcard_owns_everything_below_it(path: str, below: str) -> None:
    assert find_shared_path(path, f'{path}/{below}') is not None


@given(owned=owned_globs)
@example(owned='src/')
def test_the_root_of_the_repository_shares_a_path_with_whatever_is_owned(owned: str) -> None:
    assert find_shared_path('./', owned) is not None


@given(path=paths)
def test_a_literal_path_shares_only_itself(path: str) -> None:
    assert find_shared_path(path, path) == PurePosixPath(path).as_posix()


@given(path=paths, outer=owned_globs, inner=owned_globs)
@example(path='a/b/c', outer='a/**', inner='a/*/')
@example(path='a/b', outer='a/?', inner='a/*')
@example(path='b', outer='?*', inner='**')
def test_a_glob_that_holds_another_matches_every_file_of_it(
    path: str, outer: str, inner: str
) -> None:
    is_file_of_inner = PurePosixPath(path).full_match(f'{inner}**' if inner[-1] == '/' else inner)

    assert not (is_file_of_inner and holds_path(outer, inner)) or matches_owned(path, outer)


@given(path=paths, owned=owned_globs)
@example(path='src/queue.py', owned='src/*.py')
def test_a_glob_holds_a_file_exactly_when_it_matches_it(path: str, owned: str) -> None:
    assert holds_path(owned, path) == matches_owned(path, owned)


@wider_path_cases()
def test_a_wider_path_holds_what_lies_inside_it(outer: str, inner: str) -> None:
    assert holds_path(outer, inner)
    assert not holds_path(inner, outer)


@given(owned=owned_globs)
def test_a_glob_holds_itself(owned: str) -> None:
    assert holds_path(owned, owned)


@given(path=paths, below=paths)
def test_only_a_path_with_files_below_it_is_marked_as_a_directory(path: str, below: str) -> None:
    directories = list_directories((f'{path}/{below}',))

    assert mark_directory(path, directories) == f'{path}/'
    assert mark_directory(f'{path}/{below}', directories) == f'{path}/{below}'
