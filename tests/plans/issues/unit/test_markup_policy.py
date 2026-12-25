"""MarkupPolicy: HTML outside code is refused, and a finding's text never counts as HTML."""

import pytest
from hypothesis import given
from hypothesis import strategies as st
from red_thread_core.documents import parse_line
from red_thread_core.writers.markdown import write_markdown_line
from red_thread_plans.issues.errors import TagInIssueError
from red_thread_plans.issues.markup import MarkupPolicy

from tests.params import as_labelled_params

LABEL = 'plan 20261126-cap-retries'
FENCE = '```'


def code_with_a_tag_cases() -> pytest.MarkDecorator:
    texts = {
        'code-span': 'Return a `List<Job>`.',
        'code-span-over-two-lines': 'Return `List<Job>\nor Map<Job>`.',
        'long-code-span': 'Return ``a ` List<Job>``.',
        'fence': f'{FENCE}html\n<details>\n{FENCE}',
        'indented-fence': f'- Return this.\n\n  {FENCE}\n  List<Job>\n  {FENCE}',
        'escaped': r'Return a List\<Job>.',
    }
    return pytest.mark.parametrize('text', as_labelled_params(texts))


def no_tag_cases() -> pytest.MarkDecorator:
    texts = {
        'comparison': 'Stop when tries < 5 and wait > 2.',
        'arrow': 'job -> queue',
        'autolink': 'See <https://example.com/a>.',
        'two-type-parameters': 'Return a Map<String, Job>.',
    }
    return pytest.mark.parametrize('text', as_labelled_params(texts))


def stray_backtick_cases() -> pytest.MarkDecorator:
    texts = {
        'one-backtick': 'Return a `List<Job>.',
        'the-next-item': '- a ` here\n- a List<Job> there `',
        'the-next-paragraph': 'a ` here\n\na List<Job> there `',
        'another-length': 'a `` here, a List<Job> there `',
        'below-a-fence': f'{FENCE}\na ` here\n{FENCE}\na List<Job> there `',
    }
    return pytest.mark.parametrize('text', as_labelled_params(texts))


class TestMarkupPolicy:
    names = st.from_regex(r'[A-Za-z][A-Za-z0-9-]{0,8}', fullmatch=True)
    attributes = st.sampled_from(('', ' open', ' id="a > b"', "\nclass='a'", ' /'))
    prose = st.sampled_from(('', 'Keep it.\n\n', '- Keep the ', '`a` and '))
    pieces = st.sampled_from((
        *('<b>', '</b>', '<a href="x">', '<!--', '<?', '<', '>', '`', '``', '\\', '*', ' '),
        *('List<Job>', '1. ', '- ', 'https://example.com/<b>'),
    ))
    claims = st.lists(pieces | st.text(max_size=3), max_size=9).map(''.join)

    def find_tags(self, prose: str) -> tuple[str, ...]:
        problem = MarkupPolicy(label=LABEL, prose=prose).get_tag_problem()
        return () if problem is None else problem.tags

    @given(name=names, attribute=attributes, before=prose)
    def test_a_tag_outside_code_is_named(self, name: str, attribute: str, before: str) -> None:
        tag = f'<{name}{attribute}>'

        assert self.find_tags(f'{before}{tag} and after') == (' '.join(tag.split()),)

    def test_each_tag_is_named_once_with_the_page_it_is_in(self) -> None:
        problem = MarkupPolicy(label=LABEL, prose='<b>a</b> and <b>c</b>').get_tag_problem()

        assert isinstance(problem, TagInIssueError)
        assert problem.tags == ('<b>', '</b>')
        assert LABEL in str(problem)

    @code_with_a_tag_cases()
    def test_a_tag_in_code_is_taken(self, text: str) -> None:
        assert self.find_tags(text) == ()

    @no_tag_cases()
    def test_an_angle_bracket_that_opens_no_tag_is_taken(self, text: str) -> None:
        assert self.find_tags(text) == ()

    @stray_backtick_cases()
    def test_a_backtick_that_opens_no_code_hides_no_tag(self, text: str) -> None:
        assert self.find_tags(text) == ('<Job>',)

    @given(claim=claims)
    def test_the_text_of_a_finding_holds_no_tag(self, claim: str) -> None:
        assert self.find_tags(f'- {write_markdown_line(parse_line(claim))} [C1.e1]') == ()
