"""Epic text both ways: what init and an owner write reads back, and a broken part says why."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_plans.epics.domain import EpicFrontmatter
from red_thread_plans.epics.errors import EpicShapeError
from red_thread_plans.epics.schemas import NO_BLOCK, read_epic, write_epic
from red_thread_plans.packaged import load_epic_outline

from tests.casefile.findings.strategies import optional, short_heads, words
from tests.casefile.ledger.builders import CASE_ID
from tests.codec import YAML
from tests.params import as_params
from tests.plans.document.builders import edit_plan, find_line_number
from tests.plans.epics.builders import (
    BASE,
    EPIC_ID,
    INTENT,
    create_epic_frontmatter,
    create_fields,
    place_ticket,
    read_document,
    write_sound_epic,
)
from tests.plans.epics.strategies import sound_fields

if TYPE_CHECKING:
    from collections.abc import Mapping

    from red_thread_plans.epics.domain import EpicTicket, TicketFields

FIRST = 'cap-attempts'
SECOND = 'write-docs'
FIRST_DELIVERS = 'A capped job is not run again.'
CLOSED_BLOCK = 'dropped: null\n```\n'
OPEN_BLOCK = '```yaml\ndelivers:'


@dataclass(slots=True, kw_only=True, frozen=True)
class BrokenPart:
    name: str
    edits: tuple[tuple[str, str], ...]
    reason: str
    marks: tuple[pytest.MarkDecorator, ...] = ()


def ticket_block_fault_cases() -> pytest.MarkDecorator:
    faults = (
        BrokenPart(
            name='text-before-the-block',
            edits=((OPEN_BLOCK, f'Cap it.\n\n{OPEN_BLOCK}'),),
            reason=NO_BLOCK,
        ),
        BrokenPart(
            name='text-after-the-block',
            edits=((CLOSED_BLOCK, f'{CLOSED_BLOCK}\nCap it.\n'),),
            reason=NO_BLOCK,
        ),
        BrokenPart(
            name='two-blocks',
            edits=((CLOSED_BLOCK, f'{CLOSED_BLOCK}\n```yaml\nplan: null\n```\n'),),
            reason=NO_BLOCK,
        ),
        BrokenPart(
            name='another-language',
            edits=((OPEN_BLOCK, '```json\ndelivers:'),),
            reason=NO_BLOCK,
        ),
    )
    return pytest.mark.parametrize('fault', as_params(faults))


def ticket_fence_fault_cases() -> pytest.MarkDecorator:
    faults = (
        BrokenPart(name='unopened', edits=((OPEN_BLOCK, 'delivers:'),), reason=NO_BLOCK),
        BrokenPart(name='unclosed', edits=((CLOSED_BLOCK, 'dropped: null\n'),), reason=NO_BLOCK),
    )
    return pytest.mark.parametrize('fault', as_params(faults))


def ticket_field_fault_cases() -> pytest.MarkDecorator:
    faults = (
        BrokenPart(
            name='unknown-key',
            edits=((OPEN_BLOCK, '```yaml\nowner: me\ndelivers:'),),
            reason='owner',
        ),
        BrokenPart(name='missing-key', edits=(('worktree: queue\n', ''),), reason='worktree'),
        BrokenPart(
            name='delivers-only-spaces', edits=((FIRST_DELIVERS, "'  '"),), reason='$.delivers'
        ),
        BrokenPart(
            name='dropped-only-spaces',
            edits=(('dropped: null', "dropped: ' '"),),
            reason='$.dropped',
        ),
        BrokenPart(
            name='owns-is-one-text',
            edits=(('owns:\n- src/queue.py', 'owns: src/queue.py'),),
            reason='$.owns',
        ),
        BrokenPart(name='not-yaml', edits=(('- src/queue.py', '- *.py'),), reason='alias'),
    )
    return pytest.mark.parametrize('fault', as_params(faults))


def epic_shape_fault_cases() -> pytest.MarkDecorator:
    faults = (
        BrokenPart(name='no-opening-fence', edits=(('---\n', ''),), reason='open'),
        BrokenPart(name='no-closing-fence', edits=(('---\n\n#', '\n#'),), reason='closing'),
        BrokenPart(name='unknown-key', edits=(('status:', 'owner: me\nstatus:'),), reason='owner'),
        BrokenPart(name='missing-base', edits=((f'base: {BASE}\n', ''),), reason='base'),
        BrokenPart(
            name='base-only-spaces', edits=((f'base: {BASE}', "base: '  '"),), reason='$.base'
        ),
        BrokenPart(
            name='unknown-status', edits=(('status: draft', 'status: open'),), reason='$.status'
        ),
    )
    return pytest.mark.parametrize('fault', as_params(faults))


class TestWriteEpic:
    frontmatters = st.builds(
        EpicFrontmatter,
        id=st.just(EPIC_ID),
        title=words,
        status=st.sampled_from(('draft', 'accepted', 'done')),
        revision=st.integers(min_value=1, max_value=99),
        created=st.dates(),
        head=optional(short_heads),
        base=words,
        cases=st.dictionaries(st.sampled_from(('C1', 'C2')), words, max_size=2),
        issue=optional(words),
    )

    @given(frontmatter=frontmatters)
    def test_the_frontmatter_init_writes_reads_back_unchanged(
        self, frontmatter: EpicFrontmatter
    ) -> None:
        document = read_document(write_epic(YAML, frontmatter, load_epic_outline()))

        assert document.frontmatter == frontmatter

    @given(frontmatter=frontmatters)
    def test_the_skeleton_holds_every_section_in_order_and_no_ticket(
        self, frontmatter: EpicFrontmatter
    ) -> None:
        document = read_document(write_epic(YAML, frontmatter, load_epic_outline()))

        assert tuple(section.title for section in document.sections) == load_epic_outline().sections
        assert (document.tickets, document.faults) == ((), ())


class TestWrappedValues:
    phrases = st.lists(words, min_size=2, max_size=4)

    def read_ticket(self, wrapped: str) -> EpicTicket:
        fields = create_fields(delivers=wrapped, why=wrapped, dropped=wrapped)
        text = write_sound_epic(create_epic_frontmatter(CASE_ID), {FIRST: fields})
        (ticket,) = read_document(text).tickets
        return ticket

    @pytest.mark.regression
    @given(phrases=phrases)
    @example(phrases=['The queue caps it.', '# Not a heading'])
    def test_a_value_over_several_lines_reads_as_one(self, phrases: list[str]) -> None:
        ticket = self.read_ticket('\n'.join(phrases))

        said = {ticket.delivers.text, ticket.why.text, ticket.dropped}
        assert said == {' '.join(phrases)}


class TestReadTickets:
    fields: Mapping[str, TicketFields] = {
        FIRST: create_fields(),
        SECOND: create_fields(delivers='The cap is described.', worktree='docs', owns=('docs/',)),
    }

    @pytest.fixture
    def text(self) -> str:
        return write_sound_epic(create_epic_frontmatter(CASE_ID), self.fields)

    def assert_only_the_first_ticket_is_refused(self, text: str, reason: str) -> None:
        document = read_document(text)
        (fault,) = document.faults
        assert (fault.slug, fault.line) == (FIRST, find_line_number(text, f'### {FIRST}'))
        assert reason in fault.reason
        assert [ticket.slug for ticket in document.tickets] == [SECOND]

    @given(fields=sound_fields)
    def test_each_ticket_reads_back_with_the_line_of_its_heading(
        self, fields: dict[str, TicketFields]
    ) -> None:
        text = write_sound_epic(create_epic_frontmatter(CASE_ID), fields)

        assert read_document(text).tickets == tuple(
            place_ticket(slug, held, find_line_number(text, f'### {slug}'))
            for slug, held in fields.items()
        )

    @ticket_block_fault_cases()
    def test_a_ticket_without_one_closed_block_is_refused_and_the_next_still_reads(
        self, text: str, fault: BrokenPart
    ) -> None:
        self.assert_only_the_first_ticket_is_refused(edit_plan(text, fault.edits), fault.reason)

    @ticket_fence_fault_cases()
    def test_a_ticket_with_half_a_block_is_refused_and_takes_the_next_with_it(
        self, text: str, fault: BrokenPart
    ) -> None:
        document = read_document(edit_plan(text, fault.edits))

        assert [(held.slug, held.reason) for held in document.faults] == [(FIRST, fault.reason)]
        assert document.tickets == ()

    @ticket_field_fault_cases()
    def test_a_block_with_a_wrong_field_is_refused_with_the_field(
        self, text: str, fault: BrokenPart
    ) -> None:
        self.assert_only_the_first_ticket_is_refused(edit_plan(text, fault.edits), fault.reason)

    def test_spaces_around_a_value_are_dropped(self, text: str) -> None:
        padded = edit_plan(text, ((FIRST_DELIVERS, f"'  {FIRST_DELIVERS} '"),))

        assert read_document(padded).tickets[0].delivers.text == FIRST_DELIVERS

    def test_a_heading_under_another_section_is_no_ticket(self, text: str) -> None:
        document = read_document(edit_plan(text, ((INTENT, f'{INTENT}\n\n### Later'),)))

        assert [ticket.slug for ticket in document.tickets] == [FIRST, SECOND]
        assert document.faults == ()


class TestReadFrontmatter:
    @pytest.fixture
    def text(self) -> str:
        return write_sound_epic(create_epic_frontmatter(CASE_ID), {FIRST: create_fields()})

    @epic_shape_fault_cases()
    def test_a_broken_frontmatter_is_refused_with_what_is_wrong(
        self, text: str, fault: BrokenPart
    ) -> None:
        refused = read_epic(YAML, edit_plan(text, fault.edits))

        assert isinstance(refused, EpicShapeError)
        assert fault.reason in refused.reason

    def test_an_empty_file_is_refused(self) -> None:
        assert isinstance(read_epic(YAML, ''), EpicShapeError)
