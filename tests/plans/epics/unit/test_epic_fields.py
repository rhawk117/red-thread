"""A title no issue could take and a base git would not take are refused at init and at check."""

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_plans.epics.domain import EpicOpening
from red_thread_plans.errors import InvalidBranchError, InvalidTitleError, PlanError

from tests.casefile.findings.strategies import words
from tests.casefile.ledger.builders import CASE_ID
from tests.codec import JSON
from tests.plans.epics.builders import BASE, EPIC_ID, TITLE
from tests.plans.epics.memory import EpicState, MemoryEpic, create_tickets, open_epic

OPENING = EpicOpening(id=EPIC_ID, title=TITLE, base=BASE, case_ids=(CASE_ID,))


class TestFieldFaults:
    blanks = st.text(alphabet=' \t', max_size=4)
    faulty_branches = st.builds(
        '{}{}{}'.format, words, st.sampled_from((' ', '..', '//', '@{', *'~^:?*[\\')), words
    )

    def refuse_opening(self, opening: EpicOpening) -> PlanError:
        epic = MemoryEpic()
        with pytest.raises(PlanError) as refused:
            epic.planner.open(opening)
        assert (epic.texts, epic.tree.exclusions) == ({}, [])
        return refused.value

    def find_only_problem(self, written: str, value: str) -> PlanError:
        key = written.partition(':')[0]
        edits = ((written, f'{key}: {JSON.encode_text(value)}'),)
        (problem,) = open_epic(EpicState(tickets=create_tickets(), edits=edits)).find_problems()
        return problem

    @pytest.mark.regression
    @given(title=blanks)
    @example(title='')
    def test_a_blank_title_starts_no_epic(self, title: str) -> None:
        problem = self.refuse_opening(OPENING.replace_with(title=title))

        assert isinstance(problem, InvalidTitleError)

    @pytest.mark.regression
    @given(title=blanks)
    @example(title='  ')
    def test_a_blank_title_in_the_file_is_the_only_problem(self, title: str) -> None:
        problem = self.find_only_problem(f'title: {TITLE}', title)

        assert isinstance(problem, InvalidTitleError)

    @pytest.mark.regression
    @given(base=st.one_of(blanks, faulty_branches))
    @example(base='')
    def test_a_base_git_would_not_take_starts_no_epic(self, base: str) -> None:
        problem = self.refuse_opening(OPENING.replace_with(base=base))

        assert isinstance(problem, InvalidBranchError)
        assert (problem.field, problem.branch) == ('base', base)

    @pytest.mark.regression
    @given(base=faulty_branches)
    @example(base='main dev')
    def test_such_a_base_in_the_file_is_the_only_problem(self, base: str) -> None:
        problem = self.find_only_problem(f'base: {BASE}', base)

        assert isinstance(problem, InvalidBranchError)
        assert (problem.field, problem.branch) == ('base', base)
