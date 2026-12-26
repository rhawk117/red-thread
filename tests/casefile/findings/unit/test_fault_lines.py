"""A value that " #" would cut short is named by its line in the file, not in its block."""

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_casefile.errors import MalformedBlockError, MalformedFrontmatterError

from tests.casefile.findings.blocks import encode_block, read_case_text, write_blocks_case
from tests.casefile.ledger.builders import create_case
from tests.casefile.ledger.markdown import write_case_text

CUT_LINE = 'text: see the issue #12 and the log'
CUT_BLOCK = f'kind: open\n{CUT_LINE}\nsource: scout\n'


def find_line(text: str, line: str) -> int:
    return text.split('\n').index(line) + 1


@pytest.mark.regression
@given(count=st.integers(min_value=0, max_value=5))
@example(count=0)
def test_a_fault_in_a_block_names_its_line_in_the_file(count: int) -> None:
    good = encode_block({'kind': 'open', 'text': 'a question', 'source': 'scout'})
    text = write_blocks_case([*(good for _ in range(count)), CUT_BLOCK])

    [problem] = read_case_text(text).problems

    assert isinstance(problem, MalformedBlockError)
    assert problem.reason.startswith(f'line {find_line(text, CUT_LINE)}: ')


def test_a_fault_in_the_frontmatter_names_its_line_in_the_file() -> None:
    cut_line = 'bar: name the line and the # of tries'
    text = write_case_text(create_case()).replace('\nbar: ', f'\n{cut_line}\nsummary: ', 1)

    [problem] = read_case_text(text).problems

    assert isinstance(problem, MalformedFrontmatterError)
    assert problem.reason.startswith(f'line {find_line(text, cut_line)}: ')
