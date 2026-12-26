"""What an owner types in epic.md reads back, or is refused by its line in the file."""

import re

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_plans.epics.errors import EpicShapeError
from red_thread_plans.epics.schemas import read_epic

from tests.casefile.findings.strategies import words
from tests.casefile.ledger.builders import CASE_ID
from tests.codec import YAML
from tests.plans.document.builders import edit_plan, find_line_number
from tests.plans.epics.builders import (
    CREATED,
    create_epic_frontmatter,
    create_fields,
    read_document,
    write_sound_epic,
)
from tests.plans.epics.strategies import paths

SLUG = 'cap-attempts'
HEADING = f'### {SLUG}'
BLOCK = f'{HEADING}\n\n```yaml\n'
GLOB = '**/*.py'
NAMED_LINE = re.compile(r'line (\d+)')


def write_text(*owned: str) -> str:
    return write_sound_epic(create_epic_frontmatter(CASE_ID), {SLUG: create_fields(owns=owned)})


class TestTypedValues:
    text = write_text('src/queue.py')
    missing_days = st.from_regex(
        r'2026-(?:(?:0[1-9]|1[0-2])-3[2-9]|1[3-9]-[0-2][0-9])', fullmatch=True
    )
    comments = st.builds('{} {}'.format, st.sampled_from(('#', '##', '###')), words)

    @pytest.mark.regression
    @given(day=missing_days)
    @example(day='2026-02-30')
    def test_a_day_that_is_not_in_the_calendar_is_refused_as_the_day_of_the_epic(
        self, day: str
    ) -> None:
        text = edit_plan(self.text, ((f'created: {CREATED}', f'created: {day}'),))

        assert isinstance(read_epic(YAML, text), EpicShapeError)

    @pytest.mark.regression
    @given(day=missing_days)
    @example(day='2026-02-30')
    def test_such_a_day_in_a_block_is_a_fault_at_the_heading_of_its_ticket(self, day: str) -> None:
        document = read_document(edit_plan(self.text, (('plan: null', f'plan: {day}'),)))

        assert [(fault.slug, fault.line) for fault in document.faults] == [
            (SLUG, find_line_number(self.text, HEADING))
        ]

    @pytest.mark.regression
    @given(above=st.lists(paths, max_size=4))
    @example(above=[])
    def test_a_glob_without_quotes_is_named_by_its_line_in_the_file(self, above: list[str]) -> None:
        text = edit_plan(write_text(*above, GLOB), ((f"- '{GLOB}'", f'- {GLOB}'),))

        (fault,) = read_document(text).faults

        assert set(NAMED_LINE.findall(fault.reason)) == {str(find_line_number(text, f'- {GLOB}'))}

    @pytest.mark.regression
    @given(comment=comments)
    @example(comment='## Owned by the queue')
    @example(comment='### cap')
    def test_a_comment_in_a_block_is_never_taken_for_a_heading(self, comment: str) -> None:
        document = read_document(edit_plan(self.text, ((BLOCK, f'{BLOCK}{comment}\n'),)))

        assert document.tickets == read_document(self.text).tickets
        assert document.faults == ()
