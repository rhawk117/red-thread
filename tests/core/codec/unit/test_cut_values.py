"""A YAML value that a comment would cut short is refused, and every other comment is allowed."""

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_core.codec import create_yaml_codec
from red_thread_core.errors import MalformedDocumentError

CODEC = create_yaml_codec()


def cut_value_cases() -> pytest.MarkDecorator:
    cases = {
        'issue-number': ('delivers: as asked in #12, and kept', 1),
        'issue-number-after-one-word': ('delivers: Fixes #12', 1),
        'sentence-and-a-remark': ('delivers: keeps its count # really', 1),
        'later-key': ('slug: cap\ndelivers: see #12', 2),
        'second-line-of-a-value': ('delivers: keeps its count\n  as asked in #12', 2),
        'item-of-a-list': ('delivers:\n  - see #12', 2),
        'windows-line-ends': ('slug: cap\r\ndelivers: see #12\r\n', 2),
    }
    return pytest.mark.parametrize(
        ('text', 'line'), [pytest.param(*case, id=name) for name, case in cases.items()]
    )


def whole_value_cases() -> pytest.MarkDecorator:
    cases = {
        'remark-after-one-word': ('value: draft  # or accepted', 'draft'),
        'line-of-its-own': ('# what it brings\nvalue: keeps its count', 'keeps its count'),
        'hash-inside-a-word': ('value: a repo#12 reference', 'a repo#12 reference'),
        'quoted': ('value: "see #12"  # the owner', 'see #12'),
        'block': ('value: |-\n  see #12', 'see #12'),
        'after-a-list': ('value: [one two, three]  # both', ['one two', 'three']),
    }
    return pytest.mark.parametrize(
        ('text', 'value'), [pytest.param(*case, id=name) for name, case in cases.items()]
    )


@cut_value_cases()
def test_a_value_that_would_lose_its_end_is_refused_by_its_line(text: str, line: int) -> None:
    refused = CODEC.decode(text, dict)

    assert isinstance(refused, MalformedDocumentError)
    assert refused.reason.startswith(f'line {line}: ')


@whole_value_cases()
def test_a_value_that_loses_nothing_is_read(text: str, value: object) -> None:
    assert CODEC.decode(text, dict) == {'value': value}


@given(text=st.text())
@example(text='as asked in #12')
def test_a_text_the_codec_wrote_is_never_refused(text: str) -> None:
    assert CODEC.decode(CODEC.encode({'value': text}), dict) == {'value': text}
