"""EpicPlanner: init stamps an epic beside its cases, and loading one reads its tickets' plans."""

from typing import TYPE_CHECKING

import pytest
from red_thread_plans.epics.domain import EpicOpening
from red_thread_plans.epics.errors import (
    EpicRejectedError,
    EpicShapeError,
    TicketPlanError,
    UnknownTicketPlanError,
)
from red_thread_plans.epics.schemas import read_epic
from red_thread_plans.errors import (
    EmptySectionError,
    MissingPlanError,
    NoCasesError,
    PlanExistsError,
    UnknownCaseError,
)

from tests.casefile.ledger.builders import CASE_ID
from tests.casefile.ledger.memory import SHORT_HEAD
from tests.codec import YAML
from tests.core.timekeeping.clock import DAY
from tests.plans.epics.builders import (
    BASE,
    EPIC_ID,
    TITLE,
    create_epic_frontmatter,
    create_fields,
    place_ticket,
)
from tests.plans.epics.memory import EPIC_PATH, MemoryEpic, create_ticket_plan, name_plan

if TYPE_CHECKING:
    from red_thread_plans.epics.domain import EpicFrontmatter, EpicTicket

OPENING = EpicOpening(id=EPIC_ID, title=TITLE, base=BASE, case_ids=(CASE_ID,))
GROUNDS = '(C1.e1, C1.e2)'


@pytest.fixture
def empty_epic() -> MemoryEpic:
    return MemoryEpic()


class TestOpen:
    @pytest.fixture
    def opened_epic(self, empty_epic: MemoryEpic) -> MemoryEpic:
        empty_epic.planner.open(OPENING)
        return empty_epic

    @pytest.fixture
    def uncommitted_epic(self, empty_epic: MemoryEpic) -> MemoryEpic:
        empty_epic.tree.advance(None)
        return empty_epic

    def read_frontmatter(self, epic: MemoryEpic) -> EpicFrontmatter:
        document = read_epic(YAML, epic.texts[EPIC_PATH])
        assert not isinstance(document, EpicShapeError), document
        return document.frontmatter

    def test_the_epic_is_a_draft_with_its_case_as_c1_the_day_and_the_commit(
        self, opened_epic: MemoryEpic
    ) -> None:
        expected = create_epic_frontmatter(CASE_ID).replace_with(created=DAY, head=SHORT_HEAD)

        assert self.read_frontmatter(opened_epic) == expected

    def test_a_repository_without_a_commit_leaves_the_commit_out(
        self, uncommitted_epic: MemoryEpic
    ) -> None:
        uncommitted_epic.planner.open(OPENING)

        assert self.read_frontmatter(uncommitted_epic).head is None

    def test_the_state_directory_is_kept_out_of_git(self, opened_epic: MemoryEpic) -> None:
        assert opened_epic.tree.exclusions == ['.red-thread/']

    def test_a_fresh_epic_is_refused_until_its_intent_is_written(
        self, opened_epic: MemoryEpic
    ) -> None:
        empty = [
            problem.title
            for problem in opened_epic.find_problems()
            if isinstance(problem, EmptySectionError)
        ]

        assert empty == ['Intent', 'Tickets']

    def test_an_epic_that_is_already_there_is_kept(self, opened_epic: MemoryEpic) -> None:
        written = opened_epic.texts[EPIC_PATH]

        with pytest.raises(PlanExistsError):
            opened_epic.planner.open(OPENING.replace_with(title='Another goal'))

        assert opened_epic.texts[EPIC_PATH] == written

    def test_an_epic_on_no_case_is_refused_and_not_written(self, empty_epic: MemoryEpic) -> None:
        with pytest.raises(NoCasesError):
            empty_epic.planner.open(OPENING.replace_with(case_ids=()))

        assert empty_epic.texts == {}

    def test_an_epic_on_an_unknown_case_names_that_case(self, empty_epic: MemoryEpic) -> None:
        with pytest.raises(UnknownCaseError) as refused:
            empty_epic.planner.open(OPENING.replace_with(case_ids=(CASE_ID, '20260101-gone')))

        assert refused.value.case_id == '20260101-gone'
        assert empty_epic.texts == {}


class TestLoad:
    @pytest.fixture
    def unplanned_ticket(self) -> EpicTicket:
        return place_ticket('unplanned', create_fields())

    @pytest.fixture
    def headless_epic(self, accepted_epic: MemoryEpic) -> MemoryEpic:
        accepted_epic.edit(EPIC_PATH, ('---\n', ''))
        return accepted_epic

    @pytest.fixture
    def misread_epic(self, accepted_epic: MemoryEpic) -> MemoryEpic:
        accepted_epic.edit(name_plan('cap-attempts'), ('status: accepted', 'status: open'))
        return accepted_epic

    def test_a_missing_epic_names_its_path(self, empty_epic: MemoryEpic) -> None:
        with pytest.raises(MissingPlanError) as refused:
            empty_epic.planner.load()

        assert refused.value.path == EPIC_PATH

    def test_an_epic_without_frontmatter_is_refused(self, headless_epic: MemoryEpic) -> None:
        with pytest.raises(EpicShapeError):
            headless_epic.planner.load()

    def test_each_plan_is_held_under_the_slug_of_its_ticket(
        self, accepted_epic: MemoryEpic
    ) -> None:
        epic = accepted_epic.planner.load()

        assert {slug: plan.id for slug, plan in epic.plans.items()} == {
            ticket.slug: ticket.plan for ticket in epic.document.tickets
        }

    def test_a_plan_that_cannot_be_read_names_its_ticket_and_its_file(
        self, misread_epic: MemoryEpic
    ) -> None:
        with pytest.raises(TicketPlanError) as refused:
            misread_epic.planner.load()

        assert refused.value.ticket == 'cap-attempts'
        assert refused.value.path == name_plan('cap-attempts')
        assert 'status' in refused.value.reason

    def test_the_plan_of_a_ticket_that_has_none_cannot_be_loaded(
        self, accepted_epic: MemoryEpic, unplanned_ticket: EpicTicket
    ) -> None:
        with pytest.raises(UnknownTicketPlanError):
            accepted_epic.planner.load_plan(unplanned_ticket)


class TestCheck:
    @pytest.fixture
    def groundless_epic(self, accepted_epic: MemoryEpic) -> MemoryEpic:
        accepted_epic.write_plan(create_ticket_plan('log-attempts', status='draft'))
        for slug in ('cap-attempts', 'log-attempts', 'write-docs'):
            accepted_epic.edit(name_plan(slug), (GROUNDS, ''))
        return accepted_epic

    def test_every_accepted_plan_that_is_not_sound_is_named_and_a_draft_is_not(
        self, groundless_epic: MemoryEpic
    ) -> None:
        with pytest.raises(EpicRejectedError) as refused:
            groundless_epic.planner.check()

        assert [
            (problem.ticket, problem.path)
            for problem in refused.value.problems
            if isinstance(problem, TicketPlanError)
        ] == [(slug, name_plan(slug)) for slug in ('cap-attempts', 'write-docs')]

    def test_an_epic_whose_accepted_plans_are_sound_passes(self, accepted_epic: MemoryEpic) -> None:
        assert accepted_epic.planner.check() == accepted_epic.planner.load()
