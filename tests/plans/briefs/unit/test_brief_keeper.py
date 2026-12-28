"""BriefKeeper: which number a brief gets, what it starts with, and the faults of a whole cut."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from red_thread_plans.briefs.domain import Ticket, TicketFrontmatter, count_task, name_task
from red_thread_plans.briefs.errors import (
    BriefsRejectedError,
    NoBriefsError,
    TicketCopyError,
    UnpulledTicketError,
)
from red_thread_plans.briefs.schemas import TicketSchema
from red_thread_plans.briefs.services import BriefKeeper
from red_thread_plans.packaged import load_brief_outline, load_issue_wording

from tests.casefile.findings.strategies import words
from tests.casefile.ledger.memory import MemorySourceTree
from tests.codec import YAML
from tests.core.timekeeping.clock import DAY
from tests.plans.briefs.builders import OWNED, PROSE, SECTIONS, WRITTEN
from tests.plans.briefs.memory import MemoryBriefShelf
from tests.plans.document.builders import PLAN_ID, TITLE, fill_plan
from tests.plans.issues.builders import name_issue
from tests.plans.issues.unit.harness import ACCEPTED, create_publisher_harness

if TYPE_CHECKING:
    from red_thread_plans.briefs.domain import Brief

HEAD = '0123456789abcdef0123456789abcdef01234567'
LIGHTS = "lights: 'on'\n"


def create_schema() -> TicketSchema:
    return TicketSchema(codec=YAML, wording=load_issue_wording())


def write_ticket_text() -> str:
    harness = create_publisher_harness(*ACCEPTED)
    harness.publisher.publish()
    schema = create_schema()
    ticket = schema.create_ticket(name_issue(1), TITLE, harness.body)
    assert isinstance(ticket, Ticket), ticket
    fields = TicketFrontmatter(issue=name_issue(1), title=TITLE, read=DAY)
    return schema.write(fields, ticket)


@dataclass(slots=True, kw_only=True, frozen=True)
class KeeperHarness:
    shelf: MemoryBriefShelf
    tree: MemorySourceTree = field(default_factory=MemorySourceTree)

    @property
    def keeper(self) -> BriefKeeper:
        return BriefKeeper(
            shelf=self.shelf,
            tree=self.tree,
            schema=create_schema(),
            outline=load_brief_outline(),
            codec=YAML,
        )

    def add(self, title: str = 'Count each attempt') -> str:
        return self.keeper.add(title).stem

    def limit_ticket(self, owned: str) -> None:
        ticket = self.shelf.tickets[-1]
        assert LIGHTS in ticket
        self.shelf.write_ticket(ticket.replace(LIGHTS, f'{LIGHTS}owns: ["{owned}"]\n', 1))

    def fill(self, name: str, *edits: tuple[str, str]) -> None:
        text = fill_plan(self.shelf.briefs[name], SECTIONS)
        for old, new in (*WRITTEN, *edits):
            text = text.replace(old, new, 1)
        self.shelf.briefs[name] = text

    def load(self) -> tuple[Brief, ...]:
        return self.keeper.load().briefs

    def find_faults(self) -> str:
        with pytest.raises(BriefsRejectedError) as caught:
            self.load()
        return str(caught.value)


def create_harness(*names: str) -> KeeperHarness:
    shelf = MemoryBriefShelf(
        plan_id=PLAN_ID, tickets=[write_ticket_text()], briefs=dict.fromkeys(names, PROSE)
    )
    return KeeperHarness(shelf=shelf)


class TestAdd:
    numbers = st.sets(st.integers(min_value=1, max_value=30), max_size=5)

    @pytest.fixture
    def harness(self) -> KeeperHarness:
        return create_harness()

    @given(numbers=numbers)
    def test_a_number_that_was_used_is_not_used_again(self, numbers: set[int]) -> None:
        name = create_harness(*map(name_task, numbers)).add()

        assert count_task(name) == max(numbers, default=0) + 1

    @given(title=words)
    def test_a_fresh_brief_reads_back_and_waits_for_its_text(self, title: str) -> None:
        harness = create_harness()
        name = harness.add(title)
        harness.fill(name)

        (brief,) = harness.load()

        fields = brief.frontmatter
        assert (fields.task, fields.title) == (name, title)
        assert (fields.ticket, fields.revision, fields.agent) == (1, 1, None)
        assert tuple(section.title for section in brief.sections) == load_brief_outline().sections

    def test_a_brief_keeps_the_commit_it_was_cut_against(self, harness: KeeperHarness) -> None:
        harness.tree.advance(HEAD)
        name = harness.add()
        harness.fill(name)

        (brief,) = harness.load()

        head = brief.frontmatter.head
        assert head is not None
        assert HEAD.startswith(head)

    def test_a_ticket_that_was_not_pulled_gets_no_brief(self) -> None:
        harness = KeeperHarness(shelf=MemoryBriefShelf(plan_id=PLAN_ID))

        with pytest.raises(UnpulledTicketError):
            harness.add()

        assert not harness.shelf.briefs

    def test_a_ticket_nobody_can_read_gets_no_brief(self, harness: KeeperHarness) -> None:
        harness.shelf.write_ticket('notes')

        with pytest.raises(TicketCopyError):
            harness.add()


class TestLoad:
    @pytest.fixture
    def harness(self) -> KeeperHarness:
        harness = create_harness()
        harness.fill(harness.add())
        return harness

    def test_a_ticket_without_a_brief_is_no_cut(self) -> None:
        with pytest.raises(NoBriefsError):
            create_harness().load()

    def test_the_faults_of_every_brief_come_in_one_report(self, harness: KeeperHarness) -> None:
        harness.shelf.briefs.update({'T3': 'notes', 'plan': PROSE})
        harness.fill('T1', ('ticket: 1', 'ticket: 9'), ('task: T1', 'task: T4'))

        report = harness.find_faults()

        assert 'T3: the brief cannot be read' in report
        assert 'plan.md is not named after a task' in report
        assert 'T1: the brief is for issue 9' in report
        assert "T1: task 'T4' is not the name of the file" in report

    def test_a_brief_that_cannot_be_read_still_counts_as_there(
        self, harness: KeeperHarness
    ) -> None:
        harness.shelf.briefs['T2'] = 'notes'
        harness.fill('T1', ('depends_on: []', 'depends_on: [T2]'))

        assert 'there is no T2.md' not in harness.find_faults()

    def test_two_briefs_that_can_change_one_file_are_named(self, harness: KeeperHarness) -> None:
        harness.tree.write('src/queue/cap.py', ())
        harness.fill('T1', ('owns: []', 'owns: ["src/queue"]'))
        harness.fill(harness.add(), ('owns: []', 'owns: ["src/queue/cap.py"]'))

        assert 'T1 and T2 can both change src/queue/cap.py' in harness.find_faults()

    def test_a_path_with_files_below_it_is_not_one_of_the_files_beside_it(
        self, harness: KeeperHarness
    ) -> None:
        harness.tree.write('src/queue/cap.py', ())
        harness.fill('T1', ('owns: []', 'owns: ["src/queue"]'))
        harness.fill(harness.add(), ('owns: []', 'owns: ["src/*"]'))

        assert [brief.name for brief in harness.load()] == ['T1', 'T2']

    def test_a_path_with_files_below_it_is_foreign_to_a_ticket_that_owns_the_files_beside_it(
        self, harness: KeeperHarness
    ) -> None:
        harness.limit_ticket('src/*')
        harness.tree.write('src/queue/cap.py', ())
        harness.fill('T1', ('owns: []', 'owns: ["src/queue"]'))

        assert 'the ticket may change only src/*' in harness.find_faults()

    def test_a_brief_that_cannot_be_read_hides_no_order_and_asks_for_no_other_brief(
        self, harness: KeeperHarness
    ) -> None:
        owned = ('owns: []', f'owns: ["{OWNED}"]')
        unmet = ('meets: [1]', 'meets: []')
        harness.fill('T1', owned, unmet)
        harness.fill(harness.add(), ('meets: [1]', 'meets: all'))
        harness.fill(harness.add(), owned, unmet, ('depends_on: []', 'depends_on: [T2]'))

        report = harness.find_faults()

        assert 'T2: the brief cannot be read' in report
        assert 'can both change' not in report
        assert 'no brief meets criterion' not in report

    def test_a_brief_that_owns_a_file_of_its_own_passes(self, harness: KeeperHarness) -> None:
        harness.fill(harness.add(), ('owns: []', f'owns: ["{OWNED}"]'))

        assert [brief.name for brief in harness.load()] == ['T1', 'T2']
