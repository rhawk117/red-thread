"""A report as text: each printed command pastes into a shell as the words the step holds."""

import shlex
from pathlib import Path

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_plans.issues.commands import write_creation, write_drop, write_landing
from red_thread_plans.issues.domain import Report, Step
from red_thread_plans.issues.policy import SyncPolicy
from red_thread_plans.issues.views import HELD, IN_STEP, write_report

from tests.plans.issues.builders import create_draft, create_pull, create_tracked, name_issue
from tests.plans.issues.hub import list_commands

COMMAND_INDENT = '\n   '
ROOT = Path('work/project')


def write_edit(title: str) -> Step:
    edit = SyncPolicy(draft=create_draft(title=title), tracked=create_tracked(title='')).edit
    assert edit is not None
    return edit


class TestWriteReport:
    lines = st.text(st.characters(exclude_categories=('Cc', 'Cs', 'Zl', 'Zp')))
    created = st.builds(create_draft, title=lines, blocked_by=st.just((name_issue(7),))).map(
        write_creation
    )
    edited = lines.filter(bool).map(write_edit)
    dropped = st.builds(
        write_drop, label=st.just('ticket cap'), url=st.just(name_issue(2)), reason=lines
    )
    landed = st.builds(
        write_landing,
        label=st.just('ticket cap'),
        url=st.just(name_issue(3)),
        merged=st.just(create_pull('main')),
    )
    steps = st.lists(created | edited | dropped | landed, min_size=1, max_size=4).map(tuple)
    remarks = st.lists(lines, max_size=2).map(tuple)
    some_remarks = st.lists(lines, min_size=1, max_size=2).map(tuple)
    held_reports = st.builds(Report, waiting=some_remarks, notes=remarks) | st.builds(
        Report, waiting=remarks, notes=some_remarks
    )

    @given(title=st.text())
    def test_any_title_comes_back_whole_from_the_shell(self, title: str) -> None:
        step = write_creation(create_draft(title=title))

        *_, printed = write_report(Report(steps=(step,)), ROOT).partition(COMMAND_INDENT)

        assert tuple(shlex.split(printed)) == step.command

    @given(steps=steps)
    def test_every_command_is_printed_on_its_line_in_order(self, steps: tuple[Step, ...]) -> None:
        report = Report(steps=steps, waiting=('a merge',), notes=('a note',))

        printed = write_report(report, ROOT)

        assert list_commands(printed) == [list(step.command) for step in steps]

    def count_lines(self, said: str) -> int:
        step = Step(purpose=said, command=('gh', 'issue', 'view'))
        report = Report(steps=(step,), waiting=(said,), notes=(said,))
        return len(write_report(report, ROOT).splitlines())

    @pytest.mark.regression
    @given(said=st.text())
    @example(said='no pull request comes from branch work\ngh issue delete 1')
    def test_a_line_break_in_what_a_report_says_starts_no_line(self, said: str) -> None:
        assert self.count_lines(said) == self.count_lines('a merge')

    def test_where_to_run_comes_first_and_what_waits_follows_the_commands(self) -> None:
        report = Report(
            steps=(write_creation(create_draft()),), waiting=('a merge',), notes=('ask the owner',)
        )

        printed = write_report(report, ROOT)

        shown = (f'from {ROOT}', 'gh issue create', '- a merge', '- ask the owner')
        assert sorted(shown, key=printed.index) == list(shown)

    def test_an_empty_report_says_in_step_and_nothing_else(self) -> None:
        assert write_report(Report(), ROOT) == IN_STEP

    @pytest.mark.regression
    @given(report=held_reports)
    @example(report=Report(notes=('the issue is closed, but its plan is not done',)))
    @example(report=Report(waiting=('no pull request comes from the branch',)))
    def test_what_waits_or_is_noted_is_never_called_in_step(self, report: Report) -> None:
        opening, *_ = write_report(report, ROOT).split('\n\n')

        assert opening == HELD

    def test_a_report_with_no_step_prints_no_command(self) -> None:
        printed = write_report(Report(waiting=('a merge',)), ROOT)

        assert list_commands(printed) == []
        assert '- a merge' in printed
