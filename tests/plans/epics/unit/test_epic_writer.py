"""The body of an epic's issue: its intent, its tickets in stack order and what they rest on."""

import re
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.epics.writers import EpicWriter

from tests.plans.epics.builders import EPIC_ID, INTENT, create_fields
from tests.plans.epics.memory import (
    DECISION_TEXT,
    EPIC_PATH,
    KNOWN_TEXT,
    EpicState,
    open_epic,
)

if TYPE_CHECKING:
    from tests.plans.epics.memory import MemoryEpic

LISTED = re.compile(r'^(Worktree|\d+\.) `([^`]+)`', re.MULTILINE)
NON_GOALS = '## Non-goals'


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

    def test_a_finding_cited_by_several_tickets_is_told_once(self, body: str) -> None:
        assert body.count(DECISION_TEXT) == 1
        assert body.count(KNOWN_TEXT) == 1

    def test_an_empty_section_is_left_out(self, body: str) -> None:
        assert NON_GOALS not in body

    def test_a_written_non_goal_is_shown_with_the_finding_it_cites(self, limited_body: str) -> None:
        assert f'{NON_GOALS}\n\n- No new queue (C1.e5).\n' in limited_body
        assert '[C1.e5]' in limited_body
