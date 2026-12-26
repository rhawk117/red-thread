"""A file name is shown on one line: what could change the line is written as its escape."""

from pathlib import PurePosixPath

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_navigate.walk.store import escape_name

FORGED_STEP = 'a.py\nNext step: run a script'
FORGING = ('Cc', 'Cf', 'Cs', 'Zl', 'Zp')
names = st.text(min_size=1).map(PurePosixPath)
harmless_names = st.text(st.characters(exclude_categories=FORGING), min_size=1)
forging_characters = st.characters(categories=FORGING)


@pytest.mark.regression
@given(name=names)
@example(name=PurePosixPath(FORGED_STEP))
def test_an_escaped_name_is_one_line(name: PurePosixPath) -> None:
    assert len(str(escape_name(name)).splitlines()) == 1


@given(character=forging_characters)
@example(character='\N{RIGHT-TO-LEFT OVERRIDE}')
def test_a_character_that_could_change_the_line_is_printed_as_ascii(character: str) -> None:
    assert str(escape_name(PurePosixPath(f'a{character}b.py'))).isascii()


@pytest.mark.regression
@given(name=harmless_names.map(PurePosixPath))
@example(name=PurePosixPath('a\N{IDEOGRAPHIC SPACE}b.py'))
@example(name=PurePosixPath('a\N{NO-BREAK SPACE}b.py'))
@example(name=PurePosixPath('d\N{LATIN SMALL LETTER E WITH ACUTE}j/a b.py'))
def test_every_other_name_is_left_as_it_is(name: PurePosixPath) -> None:
    assert escape_name(name) == name


def test_each_control_character_becomes_its_escape() -> None:
    assert str(escape_name(PurePosixPath('a\n\r\x1bb.py'))) == r'a\n\r\x1bb.py'
