"""A YAML value that a comment would cut short is refused, and every other comment is allowed."""

from dataclasses import dataclass

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_core.codec import create_yaml_codec
from red_thread_core.errors import MalformedDocumentError

from tests.params import as_params

CODEC = create_yaml_codec()


@dataclass(slots=True, kw_only=True, frozen=True)
class CutValue:
    name: str
    text: str
    line: int
    marks: tuple[pytest.MarkDecorator, ...] = ()


@dataclass(slots=True, kw_only=True, frozen=True)
class WholeValue:
    name: str
    text: str
    value: object
    marks: tuple[pytest.MarkDecorator, ...] = ()


def cut_value_cases() -> pytest.MarkDecorator:
    cases = {
        'issue-number': ('delivers: as asked in #12, and kept', 1),
        'issue-number-after-one-word': ('delivers: Fixes #12', 1),
        'sentence-and-a-remark': ('delivers: keeps its count # really', 1),
        'later-key': ('slug: cap\ndelivers: see #12', 2),
        'second-line-of-a-value': ('delivers: keeps its count\n  as asked in #12', 2),
        'item-of-a-list': ('delivers:\n  - see #12', 2),
        'windows-line-ends': ('slug: cap\r\ndelivers: see #12\r\n', 2),
        'wrapped-line': ('delivers: as asked in the one\n  #12', 1),
        'wrapped-item-of-a-list': ('delivers:\n  - as asked in\n    #12 and kept', 2),
        'wrapped-below-a-blank-line': ('delivers: as asked in\n\n  #12', 1),
        'wrapped-with-windows-line-ends': ('delivers: as asked in\r\n  #12\r\n', 1),
        'wrapped-attribute': ('delivers: put back the\n  #[derive(Clone)] on Job', 1),
        'wrapped-shebang': ('delivers: the script starts with\n  #!/bin/sh and stops', 1),
        'wrapped-quote': ('delivers: the page links to\n  #"top"', 1),
        'wrapped-brace': ('delivers: the template holds\n  #{name}', 1),
        'wrapped-dash': ('delivers: the flag is\n  #-x', 1),
        'wrapped-second-hash': ('delivers: the heading starts with\n  ## and a blank', 1),
        'wrapped-below-one-word': ('delivers: Fixes\n  #12 and the retry pool', 1),
        'wrapped-number-with-a-colon': ('delivers: Fixes\n  #12: the retry pool', 1),
        'wrapped-attribute-below-one-word': ('delivers: Restore\n  #[derive(Clone)]', 1),
        'wrapped-below-nothing': ('slug: cap\ndelivers:\n  #12 and the retry pool', 2),
    }
    cut = (CutValue(name=name, text=text, line=line) for name, (text, line) in cases.items())
    return pytest.mark.parametrize('cut', as_params(cut))


def whole_value_cases() -> pytest.MarkDecorator:
    cases = {
        'remark-after-one-word': ('value: draft  # or accepted', 'draft'),
        'line-of-its-own': ('# what it brings\nvalue: keeps its count', 'keeps its count'),
        'remark-below': ('value: keeps its count\n  # the owner said so', 'keeps its count'),
        'key-commented-out-below': ('value: keeps its count\n#other: 12', 'keeps its count'),
        'nested-key-commented-out-below-one-word': ('value: draft\n  #page_url: x', 'draft'),
        'nested-key-with-no-value-commented-out': ('value: draft\n  #lights:', 'draft'),
        'remark-below-one-word': ('value: draft\n  # or accepted', 'draft'),
        'hash-inside-a-word': ('value: a repo#12 reference', 'a repo#12 reference'),
        'quoted': ('value: "see #12"  # the owner', 'see #12'),
        'block': ('value: |-\n  see #12', 'see #12'),
        'after-a-list': ('value: [one two, three]  # both', ['one two', 'three']),
    }
    whole = (WholeValue(name=name, text=text, value=held) for name, (text, held) in cases.items())
    return pytest.mark.parametrize('whole', as_params(whole))


@cut_value_cases()
def test_a_value_that_would_lose_its_end_is_refused_by_its_line(cut: CutValue) -> None:
    refused = CODEC.decode(cut.text, dict)

    assert isinstance(refused, MalformedDocumentError)
    assert refused.reason.startswith(f'line {cut.line}: ')


@whole_value_cases()
def test_a_value_that_loses_nothing_is_read(whole: WholeValue) -> None:
    assert CODEC.decode(whole.text, dict) == {'value': whole.value}


@given(text=st.text())
@example(text='as asked in #12')
def test_a_text_the_codec_wrote_is_never_refused(text: str) -> None:
    assert CODEC.decode(CODEC.encode({'value': text}), dict) == {'value': text}
