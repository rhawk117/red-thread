"""write_markdown_line: Markdown shows plain text as it was written, and code stays code."""

import re
from dataclasses import dataclass

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_core.documents import parse_line
from red_thread_core.writers.markdown import write_markdown_line

from tests.core.writers.reading import drop_brackets, read_markdown
from tests.params import as_labelled_params, as_params

API = 'https://api.example.com/v1/jobs/'
DOCS = 'https://docs.example.com/'
BARE_ADDRESS = re.compile(r'<https://[^\s<>]*>|(?<![A-Za-z])(?P<bare>https://[^\s<]*)')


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
        Escaping(name='star-behind-a-tilde', text='*args~*b', written=r'\*args~\*b'),
        Escaping(name='dunder-by-a-pair', text='__a__~b~', written=r'\_\_a\_\_\~b\~'),
    )
    return pytest.mark.parametrize('escaping', as_params(escapings))


def address_cases() -> pytest.MarkDecorator:
    escapings = (
        Escaping(name='tag', text=f'GET {API}<id> fails', written=rf'GET <{API}>\<id> fails'),
        Escaping(name='tag-and-stop', text=f'{API}.<b>', written=rf'<{API}>.\<b>'),
        Escaping(
            name='dunder',
            text=f'object.__init__ is at {DOCS}#object.__init__',
            written=rf'object.\_\_init\_\_ is at <{DOCS}#object.__init__>',
        ),
        Escaping(
            name='star', text=f'the *args form: {DOCS}*', written=rf'the \*args form: <{DOCS}>\*'
        ),
        Escaping(name='two-stars', text=f'{API}*, {DOCS}*', written=rf'<{API}>\*, <{DOCS}>\*'),
        Escaping(name='code', text=f'{API}`<id>`', written=f'<{API}>`<id>`'),
        Escaping(
            name='in-square-brackets',
            text=f'[see {DOCS}#object.__init__]',
            written=f'[see <{DOCS}#object.__init__>]',
        ),
        Escaping(
            name='in-a-link', text=f'[it]({DOCS}#__init__)', written=rf'[it\](<{DOCS}#__init__>)'
        ),
        Escaping(name='no-scheme', text='www.example.com/<id>', written=r'www\.example.com/\<id>'),
        Escaping(
            name='arrow', text=f'{DOCS}a>b<id>', written=r'https\://docs.example.com/a>b\<id>'
        ),
        Escaping(name='no-host', text='https://<host>/v1', written=r'https://\<host>/v1'),
        Escaping(name='backslash', text=rf'{DOCS}a\_b is cited', written=rf'<{DOCS}a\_b> is cited'),
        Escaping(name='backslash-and-star', text=rf'{DOCS}\*', written=rf'<{DOCS}\>*'),
        Escaping(
            name='backslash-without-a-scheme',
            text=r'www.example.com/\#a',
            written=r'www\.example.com/\\#a',
        ),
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
        'glob-over-directories': 'src/**/*.py is excluded from the run',
        'glob-from-the-root': '**/*.py is excluded from the run',
        'url': 'https://example.com/a_b/__init__/*x* is cited',
        'url-in-parentheses': '(see https://example.com/a_(b)_c)',
        'url-behind-brackets': 'jobs[0] calls https://example.com/__init__/x',
        'autolink': '<https://example.com/a>',
        'ampersand': 'R&D && QA',
        'brackets': 'jobs[0] (the first)',
        'issue-number': '#12 is open',
        'negative-number': '-1 comes back',
        'windows-path': r'C:\Users\jobs',
        'url-with-a-backslash-before-a-letter': r'https://example.com/a\b is cited',
        'code': r'`List<Job>`, `__init__`, `*a*` and `\d\.`',
    }
    return pytest.mark.parametrize('text', as_labelled_params(texts))


class TestWriteMarkdownLine:
    pieces = st.sampled_from((
        *('*', '**', '_', '__', '~', '~~', '`', '``', '\\', '<b>', '<', '&amp;', '](', '['),
        *('# ', '- ', '1. ', '> ', '[x] ', ' ', '.', 'snake_case', 'job', DOCS, '>'),
    ))
    texts = st.lists(pieces | st.text(max_size=3), max_size=9).map(''.join)
    address_pieces = st.sampled_from((
        *(API, DOCS, '<id>', '`a`', '*', '**', '__init__', '~', '[', '](', ')', ' ', '.', 'job'),
    ))
    addressed_texts = st.lists(address_pieces, max_size=9).map(''.join)

    def write(self, text: str) -> str:
        return write_markdown_line(parse_line(text))

    @live_markdown_cases()
    def test_text_that_markdown_would_act_on_is_escaped(self, escaping: Escaping) -> None:
        assert self.write(escaping.text) == escaping.written

    @address_cases()
    def test_an_address_ends_before_what_is_escaped_behind_it(self, escaping: Escaping) -> None:
        assert self.write(escaping.text) == escaping.written

    @inert_text_cases()
    def test_text_that_needs_no_escape_is_left_as_it_is(self, text: str) -> None:
        assert self.write(text) == text

    @pytest.mark.regression
    @given(text=texts)
    @example(text='a List<Job> after __init__')
    @example(text=rf'{DOCS}\*')
    def test_a_line_reads_back_as_its_text(self, text: str) -> None:
        assert read_markdown(self.write(text)) == drop_brackets(text)

    @pytest.mark.regression
    @given(text=addressed_texts)
    @example(text=f'GET {API}<id> fails')
    @example(text=f'object.__init__ is at {DOCS}#object.__init__')
    def test_an_address_takes_in_no_backslash_and_no_code(self, text: str) -> None:
        written = ''.join(BARE_ADDRESS.findall(self.write(text)))

        assert '\\' not in written
        assert '`' not in written
