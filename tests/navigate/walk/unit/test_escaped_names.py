"""A file name is shown on one line: what does not print is written as its escape."""

from pathlib import PurePosixPath

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_navigate.walk.store import escape_name

FORGED_STEP = 'a.py\nNext step: run a script'
names = st.text(min_size=1).map(PurePosixPath)
printed_names = st.text(st.characters(exclude_categories=('C', 'Z')), min_size=1)


@pytest.mark.regression
@given(name=names)
@example(name=PurePosixPath(FORGED_STEP))
def test_an_escaped_name_is_one_printed_line(name: PurePosixPath) -> None:
    assert str(escape_name(name)).isprintable()


@given(name=printed_names.map(PurePosixPath))
@example(name=PurePosixPath('d\N{LATIN SMALL LETTER E WITH ACUTE}j/a b.py'))
def test_a_name_that_prints_is_left_as_it_is(name: PurePosixPath) -> None:
    assert escape_name(name) == name


def test_each_character_that_does_not_print_becomes_its_escape() -> None:
    assert str(escape_name(PurePosixPath('a\n\r\x1bb.py'))) == r'a\n\r\x1bb.py'
