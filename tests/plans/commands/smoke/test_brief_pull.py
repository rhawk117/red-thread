"""redthread-brief pull: a published ticket is read back from its issue in another checkout."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.briefs.views import EDITED

from tests.params import as_params
from tests.plans.commands.records import REVISED, edit_record
from tests.plans.document.builders import CRITERION, TITLE

if TYPE_CHECKING:
    from pathlib import Path

    from tests.casefile.ledger.git_repository import GitRepository
    from tests.plans.commands.cli import BriefHarness
    from tests.plans.commands.loop import PublishingLoop


@dataclass(slots=True, kw_only=True, frozen=True)
class IssueName:
    name: str
    issue: str
    reason: str
    marks: tuple[pytest.MarkDecorator, ...] = ()


def refused_issue_cases() -> pytest.MarkDecorator:
    names = (
        IssueName(name='option-of-gh', issue='--web', reason='is not an issue'),
        IssueName(name='words', issue='the retry ticket', reason='is not an issue'),
        IssueName(name='number-of-no-issue', issue='99', reason='Could not resolve'),
    )
    return pytest.mark.parametrize('refused', as_params(names))


def issue_spelling_cases() -> pytest.MarkDecorator:
    spellings = {'number': '1', 'number-with-its-mark': '#1'}
    params = [pytest.param(issue, id=name) for name, issue in spellings.items()]
    return pytest.mark.parametrize('issue', params)


class TestPull:
    def test_the_ticket_is_read_where_no_plan_and_no_case_is(
        self, briefs: BriefHarness, plan: Path, issue: str
    ) -> None:
        pulled = briefs.pull(issue)

        plan_id = plan.parent.name
        path = briefs.home.joinpath(plan_id, 'ticket.md')
        assert (pulled.code, pulled.err) == (0, '')
        assert pulled.out.splitlines()[0] == f'read issue 1, "{TITLE}", into {path}'
        assert f'plan: {plan_id}, revision 1' in pulled.out
        assert f'branch: `{plan_id}`, cut from the default branch' in pulled.out
        assert 'owns: any path' in pulled.out
        assert 'lights: on' in pulled.out
        assert f'1. {CRITERION.removeprefix("- ")}' in pulled.out
        assert path.is_file()

    @issue_spelling_cases()
    @pytest.mark.usefixtures('publishing')
    def test_an_issue_is_found_by_its_number(self, briefs: BriefHarness, issue: str) -> None:
        assert briefs.pull(issue).code == 0

    @pytest.mark.usefixtures('ticket')
    def test_git_does_not_see_the_briefs(self, worktree: GitRepository) -> None:
        assert worktree.run('status', '--porcelain') == ''

    @refused_issue_cases()
    def test_a_name_that_is_no_issue_is_refused(
        self, briefs: BriefHarness, refused: IssueName
    ) -> None:
        pulled = briefs.pull(refused.issue)

        assert (pulled.code, pulled.out) == (1, '')
        assert refused.reason in pulled.err

    def test_a_second_pull_says_what_changed(
        self, briefs: BriefHarness, publishing: PublishingLoop, issue: str, first: Path
    ) -> None:
        same = briefs.pull(issue)
        edit_record(publishing.path, REVISED)
        publishing.settle('publish')

        revised = briefs.pull(issue)

        assert 'the ticket is as the last pull read it' in same.out
        assert 'the ticket went from revision 1 to 2 since the last pull' in revised.out
        assert f'it has briefs already: {first.stem}' in revised.out

    def test_an_issue_edited_by_hand_is_pointed_out(
        self, briefs: BriefHarness, publishing: PublishingLoop, issue: str, tmp_path: Path
    ) -> None:
        body = publishing.hub.find_issue(issue)['body']
        edited = tmp_path.joinpath('edited.md')
        edited.write_text(body.replace('five times', 'six times'), encoding='utf-8')
        command = (str(publishing.hub.program), 'issue', 'edit', issue, '--body-file', str(edited))
        publishing.hub.run_command(publishing.runner, command)

        assert EDITED in briefs.pull(issue).out

    def test_a_closed_ticket_is_not_built(
        self, briefs: BriefHarness, publishing: PublishingLoop, issue: str
    ) -> None:
        command = (str(publishing.hub.program), 'issue', 'close', issue, '--reason', 'completed')
        publishing.hub.run_command(publishing.runner, command)

        pulled = briefs.pull(issue)

        assert (pulled.code, pulled.out) == (1, '')
        assert f'{issue} is closed' in pulled.err

    def test_a_root_that_is_no_directory_is_named(
        self, briefs: BriefHarness, issue: str, plan: Path
    ) -> None:
        pulled = briefs.run('pull', f'--issue={issue}', '--root', str(plan))

        assert (pulled.code, pulled.out) == (1, '')
        assert f'there is no directory at {plan}' in pulled.err
