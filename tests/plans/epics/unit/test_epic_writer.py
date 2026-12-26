"""The body of an epic's issue: its intent, its tickets in stack order and what they rest on."""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.epics.writers import EpicWriter

from tests.params import as_params
from tests.plans.epics.builders import EPIC_ID, INTENT, create_fields
from tests.plans.epics.memory import (
    DECISION_TEXT,
    DOCS,
    EPIC_PATH,
    KNOWN_TEXT,
    EpicState,
    create_ticket_plan,
    open_epic,
)
from tests.plans.issues.builders import name_issue
from tests.plans.issues.cases import UNTRACKED

if TYPE_CHECKING:
    from tests.plans.epics.memory import MemoryEpic

LISTED = re.compile(r'^(Worktree|\d+\.) `([^`]+)`', re.MULTILINE)
NON_GOALS = '## Non-goals'
ELSEWHERE = 'https://github.com/example/another/issues/12'


@dataclass(slots=True, kw_only=True, frozen=True)
class LinkCase:
    name: str
    issue: str | None
    line_start: str
    epic_issue: str | None = name_issue(1)
    marks: tuple[pytest.MarkDecorator, ...] = ()


def ticket_link_cases() -> pytest.MarkDecorator:
    bare = f'1. `{DOCS}`: '
    cases = (
        LinkCase(
            name='published-beside-the-epic',
            issue=name_issue(12),
            line_start=f'1. `{DOCS}` (#12): ',
        ),
        LinkCase(name='not-published-yet', issue=None, line_start=bare),
        LinkCase(name='in-another-repository', issue=ELSEWHERE, line_start=bare),
        LinkCase(
            name='epic-not-published-yet',
            issue=name_issue(12),
            epic_issue=None,
            line_start=bare,
        ),
    )
    return pytest.mark.parametrize('case', as_params(cases))


def write_body(epic: MemoryEpic) -> str:
    sound = epic.planner.load()
    desk = epic.publisher.desk
    scribe = desk.create_scribe(sound.records, sound.document.frontmatter.head)
    return EpicWriter(epic=sound, scribe=scribe, wording=desk.wording).render()


class TestEpicWriter:
    top_first = EpicState(
        tickets={
            'cap-attempts': create_fields(after=('count-attempts',)),
            'write-docs': create_fields(worktree='docs', owns=('docs/',)),
            'old-docs': create_fields(worktree='docs', owns=('old/',), dropped='not needed'),
            'count-attempts': create_fields(),
        }
    )

    @pytest.fixture
    def epic(self) -> MemoryEpic:
        return open_epic(self.top_first)

    @pytest.fixture
    def body(self, epic: MemoryEpic) -> str:
        return write_body(epic)

    @pytest.fixture
    def limited_body(self, epic: MemoryEpic) -> str:
        epic.edit(EPIC_PATH, (f'{NON_GOALS}\n', f'{NON_GOALS}\n\n- No new queue (C1.e5).\n'))
        return write_body(epic)

    def test_each_worktree_lists_its_live_tickets_bottom_first(self, body: str) -> None:
        assert LISTED.findall(body) == [
            ('Worktree', 'queue'),
            ('1.', 'count-attempts'),
            ('2.', 'cap-attempts'),
            ('Worktree', 'docs'),
            ('1.', 'write-docs'),
        ]

    def test_the_intent_opens_the_body_and_the_file_it_comes_from_is_named(self, body: str) -> None:
        assert body.startswith(f'{INTENT}\n\n')
        assert EPIC_ID in body

    def test_a_path_the_reader_cannot_open_is_told_once(self, body: str) -> None:
        assert body.count(UNTRACKED) == 1

    def test_a_finding_cited_by_several_tickets_is_told_once(self, body: str) -> None:
        assert body.count(DECISION_TEXT) == 1
        assert body.count(KNOWN_TEXT) == 1

    def test_an_empty_section_is_left_out(self, body: str) -> None:
        assert NON_GOALS not in body

    def test_a_written_non_goal_is_shown_with_the_finding_it_cites(self, limited_body: str) -> None:
        assert f'{NON_GOALS}\n\n- No new queue (C1.e5).\n' in limited_body
        assert '[C1.e5]' in limited_body


class TestTicketLinks:
    @pytest.fixture
    def linked_body(self, case: LinkCase) -> str:
        state = EpicState(
            tickets={DOCS: create_fields(plan=DOCS)},
            plans=(create_ticket_plan(DOCS, issue=case.issue),),
            issue=case.epic_issue,
        )
        return write_body(open_epic(state))

    @ticket_link_cases()
    def test_a_slug_is_followed_by_the_number_github_links(
        self, linked_body: str, case: LinkCase
    ) -> None:
        assert f'\n{case.line_start}' in linked_body
