"""EpicPublisher.check: what publish would refuse to send is a problem before the epic is agreed."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.epics.errors import EpicRejectedError
from red_thread_plans.issues.errors import IssueOverBudgetError, SecretInIssueError

from tests.params import as_params
from tests.plans.document.builders import SOUND_SECTIONS
from tests.plans.epics.builders import INTENT
from tests.plans.epics.memory import DOCS, EPIC_PATH, FINISHED, UNWRITTEN_ISSUE, name_plan
from tests.plans.issues.builders import name_issue

if TYPE_CHECKING:
    from pathlib import Path

    from red_thread_plans.errors import PlanError

    from tests.plans.epics.memory import MemoryEpic

APPROACH = SOUND_SECTIONS['Approach']
LEAK = 'Sign in with password = hunter2hunter2'
DOCS_PLAN = name_plan(DOCS)


@dataclass(slots=True, kw_only=True, frozen=True)
class UnsendablePage:
    name: str
    path: Path
    edits: tuple[tuple[str, str], ...]
    problem: type[PlanError]
    mentions: str
    marks: tuple[pytest.MarkDecorator, ...] = ()


def unsendable_page_cases() -> pytest.MarkDecorator:
    pages = (
        UnsendablePage(
            name='secret-in-the-intent',
            path=EPIC_PATH,
            edits=((INTENT, LEAK),),
            problem=SecretInIssueError,
            mentions='the body of epic',
        ),
        UnsendablePage(
            name='secret-in-the-reason-of-a-drop',
            path=EPIC_PATH,
            edits=((f'plan: {DOCS}\ndropped: null', f'plan: {DOCS}\ndropped: {LEAK}'),),
            problem=SecretInIssueError,
            mentions='was dropped',
        ),
        UnsendablePage(
            name='secret-in-a-ticket',
            path=DOCS_PLAN,
            edits=((APPROACH, LEAK),),
            problem=SecretInIssueError,
            mentions=f'the body of ticket {DOCS}',
        ),
        UnsendablePage(
            name='ticket-over-budget',
            path=DOCS_PLAN,
            edits=((APPROACH, 'Count the attempts.\n' * 200),),
            problem=IssueOverBudgetError,
            mentions=f'ticket {DOCS}',
        ),
    )
    return pytest.mark.parametrize('page', as_params(pages))


def unsent_page_cases() -> pytest.MarkDecorator:
    leaking = (APPROACH, LEAK)
    pages = {
        'ticket-that-landed': (DOCS_PLAN, (leaking, FINISHED)),
        'ticket-still-in-draft': (DOCS_PLAN, (leaking, ('status: accepted', 'status: draft'))),
        'epic-that-is-done': (EPIC_PATH, ((INTENT, LEAK), FINISHED)),
    }
    return pytest.mark.parametrize(
        ('path', 'edits'),
        [pytest.param(path, edits, id=name) for name, (path, edits) in pages.items()],
    )


class TestCheckEpic:
    @pytest.fixture
    def unsendable(self, accepted_epic: MemoryEpic, page: UnsendablePage) -> MemoryEpic:
        accepted_epic.edit(page.path, *page.edits)
        return accepted_epic

    @pytest.fixture
    def unsent(
        self, accepted_epic: MemoryEpic, path: Path, edits: tuple[tuple[str, str], ...]
    ) -> MemoryEpic:
        accepted_epic.edit(path, *edits)
        return accepted_epic

    @pytest.fixture
    def numbered(self, draft_epic: MemoryEpic) -> MemoryEpic:
        draft_epic.edit(EPIC_PATH, (UNWRITTEN_ISSUE, f'issue: {name_issue(1)}'))
        return draft_epic

    @unsendable_page_cases()
    def test_a_page_publish_would_refuse_is_named(
        self, unsendable: MemoryEpic, page: UnsendablePage
    ) -> None:
        with pytest.raises(EpicRejectedError) as refused:
            unsendable.publisher.check()

        (problem,) = refused.value.problems
        assert isinstance(problem, page.problem)
        assert page.mentions in str(problem)

    @unsent_page_cases()
    def test_a_page_that_is_not_sent_is_not_judged(self, unsent: MemoryEpic) -> None:
        assert unsent.publisher.check().document.live

    def test_a_check_asks_github_nothing_and_writes_no_body(self, numbered: MemoryEpic) -> None:
        numbered.publisher.check()

        assert (numbered.tracker.asked, numbered.bodies.files) == ([], {})
