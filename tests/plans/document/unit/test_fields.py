"""What a frontmatter field may hold: a title an issue takes, a branch git takes, an issue link."""

import string
from dataclasses import dataclass

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_plans.errors import InvalidBranchError, InvalidTitleError, MalformedIssueError
from red_thread_plans.fields import (
    TITLE_LIMIT,
    get_branch_problem,
    get_issue_problem,
    get_title_problem,
)

from tests.params import as_labelled_params, as_params

LINE_BREAKS = ('\n', '\r', '\r\n', '\x0b', '\x0c', '\x85', chr(0x2028), chr(0x2029))
BREAKING_CATEGORIES = ('Cc', 'Zl', 'Zp')


@dataclass(slots=True, kw_only=True, frozen=True)
class TitleSize:
    name: str
    size: int
    is_taken: bool
    marks: tuple[pytest.MarkDecorator, ...] = ()


def title_size_cases(limit: int) -> pytest.MarkDecorator:
    at_limit = TitleSize(name='at-limit', size=limit, is_taken=True)
    one_over = TitleSize(name='one-over-limit', size=limit + 1, is_taken=False)
    return pytest.mark.parametrize('title', as_params((at_limit, one_over)))


def refused_branch_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'branch',
        as_labelled_params({
            'empty': '',
            'leading-dash': '-cap',
            'leading-slash': '/cap',
            'trailing-slash': 'fix/',
            'trailing-dot': 'cap.',
            'two-dots': 'fix..cap',
            'two-slashes': 'fix//cap',
            'reflog-mark': 'cap@{1}',
            'space': 'cap retries',
            'line-break': 'cap\n',
            'control-character': 'cap\x7f',
            'tilde': 'cap~1',
            'caret': 'cap^',
            'colon': 'fix:cap',
            'question-mark': 'cap?',
            'star': 'fix/*',
            'bracket': 'cap[1]',
            'backslash': r'fix\cap',
            'hidden': '.wip',
            'hidden-part': 'fix/.wip',
            'lock-file': 'wip.lock',
            'lock-file-part': 'wip.lock/cap',
            'head': 'HEAD',
        }),
    )


def taken_branch_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'branch',
        as_labelled_params({
            'dots-inside': 'release/1.2.x',
            'lock-inside': 'wip.lock.cap',
            'part-named-head': 'fix/HEAD',
            'starts-like-head': 'HEADER',
            'at-sign': 'cap@five',
            'dash-inside': 'cap-the-attempts',
        }),
    )


def refused_issue_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'issue',
        as_labelled_params({
            'empty': '',
            'bare-number': '7',
            'plain-http': 'http://github.com/example/project/issues/7',
            'no-repository': 'https://github.com/example/issues/7',
            'pull-request': 'https://github.com/example/project/pull/7',
            'issue-zero': 'https://github.com/example/project/issues/0',
            'comment': 'https://github.com/example/project/issues/7#issuecomment-1',
            'trailing-line-break': 'https://github.com/example/project/issues/7\n',
        }),
    )


class TestTitle:
    pieces = st.text(
        st.characters(codec='utf-8', exclude_categories=BREAKING_CATEGORIES), max_size=60
    )
    written = pieces.filter(str.strip)
    blanks = st.lists(st.sampled_from((' ', '\t', *LINE_BREAKS))).map(''.join)

    @given(title=written)
    def test_one_written_line_is_a_title(self, title: str) -> None:
        assert get_title_problem(title) is None

    @pytest.mark.regression
    @given(title=blanks)
    @example(title='')
    def test_a_title_of_blanks_is_refused(self, title: str) -> None:
        problem = get_title_problem(title)

        assert isinstance(problem, InvalidTitleError)
        assert (problem.title, problem.reason) == (title, 'is blank')

    @pytest.mark.regression
    @given(before=written, line_break=st.sampled_from(LINE_BREAKS), after=pieces)
    @example(before='Cap the attempts', line_break='\n', after='of each job')
    def test_a_title_over_two_lines_is_refused(
        self, before: str, line_break: str, after: str
    ) -> None:
        problem = get_title_problem(f'{before}{line_break}{after}')

        assert isinstance(problem, InvalidTitleError)
        assert problem.reason == 'holds a line break'

    @title_size_cases(TITLE_LIMIT)
    def test_a_title_is_taken_up_to_the_size_an_issue_allows(self, title: TitleSize) -> None:
        assert (get_title_problem('x' * title.size) is None) is title.is_taken


class TestBranch:
    names = st.text(f'{string.ascii_letters}{string.digits}_', min_size=1, max_size=12)
    branches = st.lists(names, min_size=1, max_size=3).map('/'.join)

    @given(branch=branches)
    def test_words_joined_by_slashes_are_a_branch(self, branch: str) -> None:
        assert get_branch_problem('branch', branch) is None

    @taken_branch_cases()
    def test_a_name_close_to_a_refused_one_is_a_branch(self, branch: str) -> None:
        assert get_branch_problem('branch', branch) is None

    @refused_branch_cases()
    def test_a_name_git_refuses_is_refused_with_its_field(self, branch: str) -> None:
        problem = get_branch_problem('base', branch)

        assert isinstance(problem, InvalidBranchError)
        assert (problem.field, problem.branch) == ('base', branch)


class TestIssue:
    names = st.text(f'{string.ascii_letters}{string.digits}-_.', min_size=1, max_size=12)
    links = st.builds(
        'https://{}/{}/{}/issues/{}'.format, names, names, names, st.integers(min_value=1)
    )

    @given(issue=st.none() | links)
    def test_no_issue_and_the_link_of_one_are_taken(self, issue: str | None) -> None:
        assert get_issue_problem(issue) is None

    @refused_issue_cases()
    def test_any_other_text_is_refused(self, issue: str) -> None:
        problem = get_issue_problem(issue)

        assert isinstance(problem, MalformedIssueError)
        assert problem.issue == issue
