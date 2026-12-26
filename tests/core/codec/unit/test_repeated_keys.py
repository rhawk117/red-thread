"""A YAML document that writes one key twice is refused, because only one of the two is read."""

from dataclasses import dataclass

import pytest
from hypothesis import given
from hypothesis import strategies as st
from red_thread_core.codec import create_yaml_codec
from red_thread_core.errors import MalformedDocumentError

from tests.params import as_params

CODEC = create_yaml_codec()


@dataclass(slots=True, kw_only=True, frozen=True)
class RepeatedKey:
    name: str
    text: str
    key: str
    line: int
    marks: tuple[pytest.MarkDecorator, ...] = ()


def repeated_key_cases() -> pytest.MarkDecorator:
    cases = {
        'top-level': ('status: draft\ntitle: Cap it\nstatus: accepted', 'status', 3),
        'same-value': ('slug: cap\nslug: cap', 'slug', 2),
        'quoted-once': ('slug: cap\n"slug": log', 'slug', 2),
        'nested': ('cases:\n  C1: one\n  C1: two', 'C1', 3),
        'in-an-item-of-a-list': ('risks:\n  - signal: a\n    signal: b', 'signal', 3),
        'in-braces': ('cases: {C1: one, C1: two}', 'C1', 1),
    }
    repeated = (
        RepeatedKey(name=name, text=text, key=key, line=line)
        for name, (text, key, line) in cases.items()
    )
    return pytest.mark.parametrize('repeated', as_params(repeated))


@repeated_key_cases()
def test_a_key_written_twice_is_refused_by_the_line_of_the_second(repeated: RepeatedKey) -> None:
    refused = CODEC.decode(repeated.text, dict)

    assert isinstance(refused, MalformedDocumentError)
    assert refused.reason.startswith(f'line {repeated.line}: the key {repeated.key!r} ')


@given(keys=st.sets(st.text(max_size=8), max_size=5))
def test_one_key_at_two_depths_is_no_repeat(keys: set[str]) -> None:
    held = dict.fromkeys(keys, 'held')
    document = {'outer': held, 'list': [held, held]}

    assert CODEC.decode(CODEC.encode(document), dict) == document
