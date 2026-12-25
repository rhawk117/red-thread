"""LandingPolicy: a branch has landed once its pull request, and each one below it, merged."""

from dataclasses import dataclass
from datetime import timedelta
from itertools import accumulate, pairwise

import pytest
from hypothesis import given
from hypothesis import strategies as st
from red_thread_plans.issues.domain import PullRequest
from red_thread_plans.issues.landing import LandingPolicy

from tests.params import as_params
from tests.plans.issues.builders import MERGED_AT, create_pull, name_pull

type Pulls = dict[str, tuple[PullRequest, ...]]

TARGET = 'main'
BRANCH = 'cap-attempts'
BASE = 'count-attempts'
RELEASE = 'release'
LATER = MERGED_AT + timedelta(hours=1)
IN_PLAY = dict.fromkeys((BRANCH, BASE), MERGED_AT.date())


@dataclass(slots=True, kw_only=True, frozen=True)
class Landing:
    name: str
    pulls: Pulls
    mentions: tuple[str, ...] = ()
    marks: tuple[pytest.MarkDecorator, ...] = ()


def branch_landed_cases() -> pytest.MarkDecorator:
    opened = create_pull(TARGET, number=9, state='CLOSED', merged_at=None)
    landed = create_pull(TARGET)
    backport = create_pull(RELEASE, number=11, merged_at=LATER)
    landings = (
        Landing(name='merged-directly', pulls={BRANCH: (landed,)}),
        Landing(name='merged-at-the-second-try', pulls={BRANCH: (opened, landed)}),
        Landing(name='merged-again-into-a-release', pulls={BRANCH: (backport, landed)}),
        Landing(
            name='release-pull-request-still-open',
            pulls={BRANCH: (create_pull(RELEASE, state='OPEN', merged_at=None), landed)},
        ),
        Landing(
            name='carried-by-a-branch-outside-the-work',
            pulls={
                BRANCH: (create_pull('develop'),),
                'develop': (create_pull(TARGET, number=11, merged_at=LATER),),
            },
        ),
        Landing(
            name='open-pull-request-of-a-fork-beside-it',
            pulls={
                BRANCH: (
                    create_pull(TARGET, state='OPEN', merged_at=None, is_cross_repository=True),
                    landed,
                )
            },
        ),
        Landing(
            name='base-merged-again-later',
            pulls={
                BRANCH: (create_pull(BASE),),
                BASE: (
                    create_pull(TARGET, number=11, merged_at=MERGED_AT - timedelta(hours=1)),
                    create_pull(TARGET, number=12, merged_at=LATER),
                ),
            },
        ),
        Landing(
            name='stack-merged-in-one-second',
            pulls={BRANCH: (create_pull(BASE),), BASE: (create_pull(TARGET, number=11),)},
        ),
    )
    return pytest.mark.parametrize('landing', as_params(landings))


def branch_unlanded_cases() -> pytest.MarkDecorator:
    pending = create_pull(TARGET, number=11, state='OPEN', merged_at=None)
    closed = create_pull(TARGET, number=11, state='CLOSED', merged_at=None)
    stacked = create_pull(BASE)
    landings = (
        Landing(name='no-pull-request', pulls={}, mentions=(BRANCH,)),
        Landing(name='still-open', pulls={BRANCH: (pending,)}, mentions=(name_pull(11), 'open')),
        Landing(
            name='reopened-after-a-merge',
            pulls={BRANCH: (create_pull(TARGET), pending)},
            mentions=(name_pull(11), 'open'),
        ),
        Landing(
            name='open-into-a-branch-of-the-work-after-a-merge',
            pulls={
                BRANCH: (
                    create_pull(TARGET),
                    create_pull(BASE, number=11, state='OPEN', merged_at=None),
                )
            },
            mentions=(name_pull(11), 'open'),
        ),
        Landing(
            name='merged-the-day-before-the-plan-was-written',
            pulls={BRANCH: (create_pull(TARGET, merged_at=MERGED_AT - timedelta(days=1)),)},
            mentions=(name_pull(10), 'before the plan was written'),
        ),
        Landing(
            name='merged-from-a-fork-alone',
            pulls={BRANCH: (create_pull(TARGET, is_cross_repository=True),)},
            mentions=(name_pull(10), 'fork', 'ask the owner'),
        ),
        Landing(
            name='closed-without-merging',
            pulls={BRANCH: (closed,)},
            mentions=(name_pull(11), 'without merging'),
        ),
        Landing(
            name='base-with-no-pull-request',
            pulls={BRANCH: (stacked,)},
            mentions=(stacked.url, BASE, TARGET),
        ),
        Landing(
            name='base-still-open',
            pulls={BRANCH: (stacked,), BASE: (pending,)},
            mentions=(stacked.url, BASE, TARGET),
        ),
        Landing(
            name='base-closed-without-merging',
            pulls={BRANCH: (stacked,), BASE: (closed,)},
            mentions=(stacked.url, BASE, TARGET),
        ),
        Landing(
            name='merged-after-its-base-had-merged',
            pulls={
                BRANCH: (create_pull(BASE, merged_at=LATER),),
                BASE: (create_pull(TARGET, number=11),),
            },
            mentions=(stacked.url, BASE, 'after'),
        ),
    )
    return pytest.mark.parametrize('landing', as_params(landings))


def merge_down(branches: list[str], last: str, gaps: list[timedelta]) -> Pulls:
    moments = [MERGED_AT + waited for waited in accumulate(gaps)]
    merges = zip(pairwise((*branches, last)), moments, strict=True)
    return {
        branch: (create_pull(base, number=number, merged_at=moment),)
        for number, ((branch, base), moment) in enumerate(merges, 1)
    }


class TestLandingPolicy:
    gaps = st.lists(
        st.timedeltas(min_value=timedelta(), max_value=timedelta(days=30)),
        min_size=1,
        max_size=6,
    )

    def find_problem(self, landing: Landing) -> str | None:
        policy = LandingPolicy(pulls=landing.pulls, target=TARGET, created=IN_PLAY)
        return policy.get_landing_problem(BRANCH)

    @branch_landed_cases()
    def test_a_landed_branch_has_no_problem(self, landing: Landing) -> None:
        assert self.find_problem(landing) is None

    @branch_unlanded_cases()
    def test_an_unlanded_branch_says_what_holds_it(self, landing: Landing) -> None:
        problem = self.find_problem(landing)

        assert problem is not None
        assert [word for word in landing.mentions if word not in problem] == []

    @given(gaps=gaps)
    def test_a_stack_merged_from_its_top_down_lands_whole(self, gaps: list[timedelta]) -> None:
        branches = [f'ticket-{number}' for number in range(len(gaps))]
        policy = LandingPolicy(pulls=merge_down(branches, TARGET, gaps), target=TARGET)

        assert [policy.get_landing_problem(branch) for branch in branches] == [None] * len(gaps)

    @given(gaps=gaps)
    def test_branches_merged_in_a_loop_never_land(self, gaps: list[timedelta]) -> None:
        branches = [f'ticket-{number}' for number in range(len(gaps))]
        first, *_ = branches
        policy = LandingPolicy(pulls=merge_down(branches, first, gaps), target=TARGET)

        assert all(map(policy.get_landing_problem, branches))
