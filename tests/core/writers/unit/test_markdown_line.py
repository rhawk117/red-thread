"""write_markdown_line: Markdown shows plain text as it was written, and code stays code."""

from dataclasses import dataclass

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_core.documents import parse_line
from red_thread_core.writers.markdown import write_markdown_line

from tests.core.writers.reading import read_markdown
from tests.params import as_labelled_params, as_params


@dataclass(slots=True, kw_only=True, frozen=True)
class Escaping:
    name: str
    text: str
    written: str
    marks: tuple[pytest.MarkDecorator, ...] = ()


def live_markdown_cases() -> pytest.MarkDecorator:
    escapings = (
        Escaping(name='type-parameter', text='a List<Job>', written=r'a List\<Job>'),
        Escaping(name='tag', text='<details open> folds', written=r'\<details open> folds'),
        Escaping(name='closing-tag', text='a </p> b', written=r'a \</p> b'),
        Escaping(name='comment', text='a <!-- b', written=r'a \<!-- b'),
        Escaping(name='dunder', text='__init__ fails', written=r'\_\_init\_\_ fails'),
        Escaping(name='bold', text='**five** jobs', written=r'\*\*five\*\* jobs'),
        Escaping(name='two-globs', text='src/*.py, lib/*.py', written=r'src/\*.py, lib/\*.py'),
        Escaping(name='strikethrough', text='a~2..a~1', written=r'a\~2..a\~1'),
        Escaping(name='pair-around-code', text='*a `b` c*', written=r'\*a `b` c\*'),
        Escaping(name='link', text='see [a](b)', written=r'see [a\](b)'),
        Escaping(name='entity', text='a &lt; b', written=r'a \&lt; b'),
        Escaping(name='lone-backtick', text='a ` b', written=r'a \` b'),
        Escaping(name='backslash', text=r'src\*.py', written=r'src\\*.py'),
        Escaping(name='backslash-at-the-end', text='C:\\', written='C:\\\\'),
        Escaping(name='heading', text='## Done when', written=r'#\# Done when'),
        Escaping(name='list-item', text='- a job', written=r'\- a job'),
        Escaping(name='numbered-item', text='1. a job', written=r'1\. a job'),
        Escaping(name='task-item', text='[x] a job', written=r'\[x] a job'),
        Escaping(name='quote', text='> a job', written=r'\> a job'),
        Escaping(name='fence', text='~~~ a job', written=r'\~~~ a job'),
        Escaping(name='rule', text='---', written=r'--\-'),
        Escaping(name='definition', text='[a]: b', written=r'\[a]: b'),
    )
    return pytest.mark.parametrize('escaping', as_params(escapings))


def inert_text_cases() -> pytest.MarkDecorator:
    texts = {
        'snake-case': 'snake_case_name calls _private',
        'dunder-beside-snake-case': '`__init__` sets retry_count',
        'stars-that-only-open': 'src/*.py takes *args and **options',
        'spaced-stars': '2 * 3 * 4',
        'tildes-that-only-open': '~/.cache after ~5 s',
        'comparison': 'x < 3 and y > 2',
        'two-type-parameters': 'Map<String, Job>',
        'url': 'https://example.com/a_b/__init__/*x* is cited',
        'autolink': '<https://example.com/a>',
        'ampersand': 'R&D && QA',
        'brackets': 'jobs[0] (the first)',
        'issue-number': '#12 is open',
        'negative-number': '-1 comes back',
        'windows-path': r'C:\Users\jobs',
        'code': r'`List<Job>`, `__init__`, `*a*` and `\d\.`',
    }
    return pytest.mark.parametrize('text', as_labelled_params(texts))


class TestWriteMarkdownLine:
    pieces = st.sampled_from((
        *('*', '**', '_', '__', '~', '~~', '`', '``', '\\', '<b>', '<', '&amp;', '](', '['),
        *('# ', '- ', '1. ', '> ', '[x] ', ' ', '.', 'snake_case', 'job'),
    ))
    texts = st.lists(pieces | st.text(max_size=3), max_size=9).map(''.join)

    def write(self, text: str) -> str:
        return write_markdown_line(parse_line(text))

    @live_markdown_cases()
    def test_text_that_markdown_would_act_on_is_escaped(self, escaping: Escaping) -> None:
        assert self.write(escaping.text) == escaping.written

    @inert_text_cases()
    def test_text_that_needs_no_escape_is_left_as_it_is(self, text: str) -> None:
        assert self.write(text) == text

    @pytest.mark.regression
    @given(text=texts)
    @example(text='a List<Job> after __init__')
    def test_a_line_reads_back_as_its_text(self, text: str) -> None:
        assert read_markdown(self.write(text)) == text
