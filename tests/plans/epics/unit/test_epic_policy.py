"""An epic is sound when it is written whole, its cases exist and its tickets keep apart."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from red_thread_plans.epics.errors import (
    DependencyCycleError,
    DuplicateNameError,
    GroundlessTicketError,
    MissingOwnsError,
    NoTicketsError,
    UnclaimedPlanError,
    UnknownDependencyError,
    WorktreeCollisionError,
)
from red_thread_plans.errors import (
    EmptyCasesError,
    EmptySectionError,
    MalformedIssueError,
    MissingSectionError,
    RetiredFindingError,
    StrayTextError,
    UnknownCaseError,
    UnknownFindingError,
    WrongFindingKindError,
)

from tests.casefile.ledger.builders import CASE_ID
from tests.params import as_params
from tests.plans.epics.builders import INTENT, TITLE, WHY, create_fields
from tests.plans.epics.memory import (
    DOCS,
    EpicState,
    create_ticket_plan,
    create_tickets,
    open_epic,
)
from tests.plans.epics.strategies import sound_fields
from tests.plans.issues.builders import name_issue

if TYPE_CHECKING:
    from red_thread_plans.epics.domain import TicketFields
    from red_thread_plans.errors import PlanError

OLD = 'old-docs'


@dataclass(slots=True, kw_only=True, frozen=True)
class EpicCase:
    name: str
    state: EpicState
    issue_types: tuple[type[PlanError], ...] = ()
    marks: tuple[pytest.MarkDecorator, ...] = ()


def edit_sound(*edits: tuple[str, str]) -> EpicState:
    return EpicState(tickets=create_tickets(), edits=edits)


def epic_name_fault_cases() -> pytest.MarkDecorator:
    twin = create_fields(worktree='docs', owns=('guide/',))
    linked = create_fields(worktree='docs', plan=DOCS, dropped='not needed')
    faults = (
        EpicCase(
            name='two-tickets-of-one-slug',
            state=EpicState(
                tickets={**create_tickets(), OLD: twin}, edits=((f'### {OLD}', f'### {DOCS}'),)
            ),
            issue_types=(DuplicateNameError,),
        ),
        EpicCase(
            name='two-tickets-of-one-plan',
            state=EpicState(
                tickets={**create_tickets(plan=DOCS), OLD: linked},
                plans=(create_ticket_plan(DOCS),),
            ),
            issue_types=(DuplicateNameError,),
        ),
        EpicCase(
            name='no-ticket',
            state=EpicState(tickets={}),
            issue_types=(EmptySectionError, NoTicketsError),
        ),
        EpicCase(
            name='a-ticket-after-itself',
            state=EpicState(tickets=create_tickets(after=(DOCS,))),
            issue_types=(DependencyCycleError,),
        ),
        EpicCase(
            name='two-worktrees-on-one-path',
            state=EpicState(tickets={DOCS: twin, OLD: twin.replace_with(worktree='old')}),
            issue_types=(WorktreeCollisionError,),
        ),
        EpicCase(
            name='the-whole-repository-and-a-path-in-it',
            state=EpicState(
                tickets={DOCS: twin, OLD: twin.replace_with(worktree='old', owns=('./',))}
            ),
            issue_types=(WorktreeCollisionError,),
        ),
        EpicCase(
            name='plan-that-no-ticket-names',
            state=EpicState(tickets=create_tickets(), plans=(create_ticket_plan(DOCS),)),
            issue_types=(UnclaimedPlanError,),
        ),
    )
    return pytest.mark.parametrize('case', as_params(faults))


def epic_text_fault_cases() -> pytest.MarkDecorator:
    faults = (
        EpicCase(
            name='issue-that-is-a-number',
            state=edit_sound(('issue: null', "issue: '#12'")),
            issue_types=(MalformedIssueError,),
        ),
        EpicCase(
            name='heading-taken-out',
            state=edit_sound(('## Non-goals\n', '')),
            issue_types=(MissingSectionError,),
        ),
        EpicCase(
            name='text-above-the-first-heading',
            state=edit_sound((f'# {TITLE}\n', f'# {TITLE}\n\nNo payment job is retried.\n')),
            issue_types=(StrayTextError,),
        ),
        EpicCase(
            name='blank-intent', state=edit_sound((INTENT, ' ')), issue_types=(EmptySectionError,)
        ),
        EpicCase(
            name='unknown-finding-in-the-intent',
            state=edit_sound(('(C1.e1)', '(C1.e9)')),
            issue_types=(UnknownFindingError,),
        ),
        EpicCase(
            name='retired-finding-in-the-intent',
            state=edit_sound(('(C1.e1)', '(C1.e4)')),
            issue_types=(RetiredFindingError,),
        ),
        EpicCase(
            name='unknown-finding-in-the-changes',
            state=edit_sound(('## Changes\n', '## Changes\n\n- The cap was four (C1.e9).\n')),
            issue_types=(UnknownFindingError,),
        ),
        EpicCase(
            name='case-that-is-not-there',
            state=edit_sound((f'C1: {CASE_ID}', 'C1: 20260101-gone')),
            issue_types=(UnknownCaseError,),
        ),
        EpicCase(
            name='no-case-under-cited-findings',
            state=edit_sound((f'cases:\n  C1: {CASE_ID}', 'cases: {}')),
            issue_types=(EmptyCasesError,),
        ),
    )
    return pytest.mark.parametrize('case', as_params(faults))


def sound_epic_cases() -> pytest.MarkDecorator:
    dropped = create_fields(why='It was asked for.', worktree='old', dropped='not needed')
    cases = (
        EpicCase(name='plain', state=edit_sound()),
        EpicCase(
            name='linked-plan',
            state=EpicState(
                tickets=create_tickets(plan=DOCS), plans=(create_ticket_plan(DOCS, status='draft'),)
            ),
        ),
        EpicCase(name='open-question-in-the-intent', state=edit_sound(('(C1.e1)', '(C1.e3)'))),
        EpicCase(
            name='dropped-ticket-on-a-shared-path-with-no-finding',
            state=EpicState(tickets={**create_tickets(), OLD: dropped}),
        ),
        EpicCase(
            name='every-ticket-dropped',
            state=EpicState(tickets={DOCS: create_fields(dropped='not needed')}),
        ),
        EpicCase(
            name='plan-of-a-dropped-ticket-and-plan-of-another-epic',
            state=EpicState(
                tickets={**create_tickets(), OLD: dropped.replace_with(plan=OLD)},
                plans=(create_ticket_plan(OLD), create_ticket_plan(DOCS).replace_with(epic=None)),
            ),
        ),
        EpicCase(
            name='done-epic-with-a-retired-finding-in-the-intent',
            state=EpicState(
                tickets=create_tickets(), status='done', edits=(('(C1.e1)', '(C1.e4)'),)
            ),
        ),
        EpicCase(
            name='retired-finding-in-the-changes',
            state=edit_sound(('## Changes\n', '## Changes\n\n- The cap was four (C1.e4).\n')),
        ),
        EpicCase(name='issue', state=EpicState(tickets=create_tickets(), issue=name_issue(12))),
    )
    return pytest.mark.parametrize('case', as_params(cases))


class TestEpicPolicy:
    everywhere = EpicState(
        tickets=create_tickets(why='The owner wants it.', owns=(), after=('ghost',)),
        edits=((WHY, 'It is asked for. (C1.e3)'), (INTENT, '')),
    )

    def assert_only_these_are_named(self, case: EpicCase) -> None:
        problems = open_epic(case.state).find_problems()
        assert tuple(map(type, problems)) == case.issue_types, problems

    @epic_name_fault_cases()
    def test_tickets_that_do_not_fit_together_are_named_once(self, case: EpicCase) -> None:
        self.assert_only_these_are_named(case)

    @epic_text_fault_cases()
    def test_a_fault_outside_the_tickets_is_named_once(self, case: EpicCase) -> None:
        self.assert_only_these_are_named(case)

    @sound_epic_cases()
    def test_a_sound_epic_has_no_problem(self, case: EpicCase) -> None:
        self.assert_only_these_are_named(case)

    @given(tickets=sound_fields)
    def test_every_sound_set_of_tickets_makes_a_sound_epic(
        self, tickets: dict[str, TicketFields]
    ) -> None:
        assert open_epic(EpicState(tickets=tickets)).find_problems() == ()

    def test_every_fault_is_named_in_one_pass(self) -> None:
        problems = open_epic(self.everywhere).find_problems()

        assert {type(problem) for problem in problems} == {
            EmptySectionError,
            GroundlessTicketError,
            MissingOwnsError,
            UnknownDependencyError,
            WrongFindingKindError,
        }
