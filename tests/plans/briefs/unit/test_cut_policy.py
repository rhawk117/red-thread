"""CutPolicy: briefs that can run at the same time share no file, and every criterion is met."""

from itertools import chain, combinations
from typing import TYPE_CHECKING

from hypothesis import given
from hypothesis import strategies as st
from red_thread_plans.briefs.errors import (
    BriefCollisionError,
    BriefCycleError,
    UnmetCriterionError,
)
from red_thread_plans.briefs.policy import CutPolicy
from red_thread_plans.globs import find_shared_path
from red_thread_plans.graphs import list_waves

from tests.plans.briefs.builders import CRITERIA, OWNED, create_brief, create_cut
from tests.plans.epics.strategies import matches_owned

if TYPE_CHECKING:
    from red_thread_plans.briefs.domain import Brief
    from red_thread_plans.policy import Problems

type Briefs = tuple[Brief, ...]

GLOBS = ('src/a.py', 'src/b.py', 'src/', 'docs/', '**/*.py', 'docs/use.md')


@st.composite
def ordered_briefs(draw: st.DrawFn) -> Briefs:
    count = draw(st.integers(min_value=1, max_value=5))
    names = tuple(f'T{number}' for number in range(1, count + 1))
    return tuple(
        create_brief(
            name,
            depends_on=tuple(draw(st.sets(st.sampled_from(names[:index] or ('T1',)))))
            if index
            else (),
            owns=tuple(draw(st.lists(st.sampled_from(GLOBS), max_size=2, unique=True))),
        )
        for index, name in enumerate(names)
    )


def find_issues(*briefs: Brief, is_complete: bool = True) -> Problems:
    return CutPolicy(cut=create_cut(*briefs), is_complete=is_complete).get_cut_issues()


def can_meet(first: Brief, second: Brief) -> bool:
    pairs = ((a, b) for a in first.frontmatter.owns for b in second.frontmatter.owns)
    return any(find_shared_path(left, right) is not None for left, right in pairs)


@given(briefs=ordered_briefs())
def test_two_briefs_of_one_wave_share_a_file_exactly_when_a_collision_names_them(
    briefs: Briefs,
) -> None:
    cut = create_cut(*briefs)
    collisions = CutPolicy(cut=cut).get_collision_issues()
    named = {(issue.first, issue.second) for issue in collisions}
    waves = list_waves(cut.graph)

    side_by_side = chain.from_iterable(combinations(wave, 2) for wave in waves)
    held = cut.by_name

    assert all(((a, b) in named) == can_meet(held[a], held[b]) for a, b in side_by_side)


@given(briefs=ordered_briefs())
def test_a_collision_names_a_path_both_briefs_own(briefs: Briefs) -> None:
    cut = create_cut(*briefs)

    assert all(
        any(matches_owned(issue.example, owned) for owned in cut.by_name[name].frontmatter.owns)
        for issue in CutPolicy(cut=cut).get_collision_issues()
        for name in (issue.first, issue.second)
    )


def test_a_brief_that_waits_through_another_may_change_the_same_file() -> None:
    briefs = (
        create_brief('T1'),
        create_brief('T2', depends_on=('T1',), owns=()),
        create_brief('T3', depends_on=('T2',)),
    )

    assert find_issues(*briefs) == ()


def test_briefs_that_could_run_at_once_on_one_file_are_refused() -> None:
    (issue,) = find_issues(create_brief('T1'), create_brief('T2', owns=('src/',)))

    assert isinstance(issue, BriefCollisionError)
    assert (issue.first, issue.second, issue.example) == ('T1', 'T2', OWNED)


def test_briefs_on_different_lines_that_do_not_wait_for_each_other_are_refused() -> None:
    briefs = (
        create_brief('T1'),
        create_brief('T2', owns=()),
        create_brief('T3', depends_on=('T2',)),
    )

    (issue,) = find_issues(*briefs)

    assert isinstance(issue, BriefCollisionError)
    assert (issue.first, issue.second, issue.example) == ('T1', 'T3', OWNED)


def test_a_cycle_is_named_in_order() -> None:
    first = create_brief('T1', depends_on=('T2',))
    second = create_brief('T2', depends_on=('T1',))

    (issue,) = find_issues(first, second)

    assert isinstance(issue, BriefCycleError)
    assert issue.cycle in {('T1', 'T2', 'T1'), ('T2', 'T1', 'T2')}


def test_a_brief_that_waits_for_itself_is_a_cycle() -> None:
    assert tuple(map(type, find_issues(create_brief(depends_on=('T1',))))) == (BriefCycleError,)


def test_a_criterion_no_brief_meets_is_named_with_its_text() -> None:
    (issue,) = find_issues(create_brief(meets=(1,)), create_brief('T2', owns=(), meets=()))

    assert isinstance(issue, UnmetCriterionError)
    assert (issue.number, issue.text) == (2, CRITERIA[1])


def test_criteria_and_collisions_wait_until_every_brief_can_be_read() -> None:
    briefs = (create_brief(meets=()), create_brief('T3', depends_on=('T2',), meets=()))

    assert find_issues(*briefs, is_complete=False) == ()
