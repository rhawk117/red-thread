"""CommitPolicy: which commits of a stacked branch are the work of which ticket."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.epics.policy import WorktreeStack
from red_thread_plans.issues.policy import LandingPolicy
from red_thread_plans.progress.policy import CommitPolicy

from tests.params import as_params
from tests.plans.epics.builders import BASE, create_epic_frontmatter
from tests.plans.epics.memory import create_ticket_plan
from tests.plans.issues.builders import create_pull
from tests.plans.progress.builders import (
    create_commit,
    create_open_pull,
    create_pull_commit,
    create_ticket,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from red_thread_plans.issues.domain import PullRequest
    from red_thread_plans.progress.domain import Commit

BOTTOM, MIDDLE, TOP = SLUGS = ('count-attempts', 'cap-attempts', 'log-attempts')
MINUTES_PER_WEEK = 7 * 24 * 60
OLD = create_commit(minutes=-MINUTES_PER_WEEK, sha='old')
COUNT = create_commit(sha='count')
CAP = create_commit(minutes=5, sha='cap')
LOG = create_commit(minutes=9, sha='log')
COUNT_AMENDED = COUNT.replace_with(sha='count-amended', message='feat: count each')
COUNT_REBASED = COUNT.replace_with(sha='count-rebased')
CAP_REBASED = CAP.replace_with(sha='cap-rebased')
CAP_MERGE = create_commit('Merge the cap (T1)', 40, sha='cap-merge')
LOG_MERGE = create_commit('Merge the log (T1)', 30, sha='log-merge')
PULLED_COUNT = create_pull_commit('feat: count', sha='count')
PULLED_CAP = create_pull_commit('feat: cap', 5, sha='cap')
PULLED_LOG = create_pull_commit('feat: log', 9, sha='log')
PULLED_LOG_MERGE = create_pull_commit('Merge the log (T1)', 30, sha='log-merge')
CAP_MERGED = create_pull(BOTTOM, commits=(PULLED_CAP,), merge='cap-merge')
CAP_MERGED_WITH_A_COPY = CAP_MERGED.replace_with(commits=(PULLED_COUNT, PULLED_CAP))
CAP_MERGED_BY_REBASE = create_pull(BOTTOM, commits=(PULLED_CAP,), merge='cap-rebased')


@dataclass(slots=True, kw_only=True, frozen=True)
class Branches:
    name: str
    commits: Mapping[str, tuple[Commit, ...]]
    own: Mapping[str, tuple[Commit, ...]]
    pulls: Mapping[str, tuple[PullRequest, ...]] = field(default_factory=dict)
    copies: Mapping[str, tuple[Commit, ...]] = field(default_factory=dict)
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def policy(self) -> CommitPolicy:
        plans = {slug: create_ticket_plan(slug) for slug in SLUGS}
        created = {plan.work_branch: plan.created for plan in plans.values()}
        tickets = tuple(map(create_ticket, SLUGS))
        return CommitPolicy(
            stack=WorktreeStack(epic=create_epic_frontmatter(), tickets=tickets, plans=plans),
            landing=LandingPolicy(target=BASE, pulls=self.pulls, created=created),
            copies={
                slug: (commits, self.copies.get(slug, ())) for slug, commits in self.commits.items()
            },
        )

    def share_out(self) -> dict[str, tuple[Commit, ...]]:
        policy = self.policy
        shared = {ticket.slug: policy.list_own(ticket) for ticket in policy.stack.tickets}
        return {slug: commits for slug, commits in shared.items() if commits}


def branches_cases() -> pytest.MarkDecorator:
    branches = (
        Branches(name='nothing-built', commits={}, own={}),
        Branches(
            name='older-than-the-plan', commits={BOTTOM: (COUNT, OLD)}, own={BOTTOM: (COUNT,)}
        ),
        Branches(
            name='cut-from-the-branch-below',
            commits={BOTTOM: (COUNT,), MIDDLE: (CAP, COUNT)},
            own={BOTTOM: (COUNT,), MIDDLE: (CAP,)},
        ),
        Branches(
            name='nothing-of-its-own-yet',
            commits={BOTTOM: (COUNT,), MIDDLE: (COUNT,)},
            own={BOTTOM: (COUNT,)},
        ),
        Branches(
            name='branch-below-amended-since',
            commits={BOTTOM: (COUNT_AMENDED,), MIDDLE: (COUNT,)},
            own={BOTTOM: (COUNT_AMENDED,)},
        ),
        Branches(
            name='branch-below-amended-while-the-one-above-is-in-review',
            commits={BOTTOM: (COUNT_AMENDED,), MIDDLE: (CAP, COUNT)},
            pulls={MIDDLE: (create_open_pull(BOTTOM, commits=(PULLED_COUNT, PULLED_CAP)),)},
            own={BOTTOM: (COUNT_AMENDED,), MIDDLE: (CAP,)},
        ),
    )
    return pytest.mark.parametrize('branches', as_params(branches))


def merged_branches_cases() -> pytest.MarkDecorator:
    own = {BOTTOM: (COUNT,), MIDDLE: (CAP,)}
    above = {MIDDLE: (CAP, COUNT)}
    branches = (
        Branches(
            name='by-a-merge-commit',
            commits={BOTTOM: (CAP_MERGE, CAP, COUNT), **above},
            pulls={MIDDLE: (CAP_MERGED,)},
            own=own,
        ),
        Branches(
            name='by-a-squash',
            commits={BOTTOM: (CAP_MERGE, COUNT), **above},
            pulls={MIDDLE: (CAP_MERGED,)},
            own=own,
        ),
        Branches(
            name='by-a-rebase',
            commits={BOTTOM: (CAP_REBASED, COUNT), **above},
            pulls={MIDDLE: (CAP_MERGED_BY_REBASE,)},
            own=own,
        ),
        Branches(
            name='and-rebased-afterwards',
            commits={BOTTOM: (CAP_REBASED, COUNT), **above},
            pulls={MIDDLE: (CAP_MERGED,)},
            own=own,
        ),
        Branches(
            name='and-rebased-afterwards-in-one-copy-of-the-branch',
            commits={BOTTOM: (CAP_MERGE, CAP, COUNT), **above},
            copies={BOTTOM: (CAP_REBASED, COUNT_REBASED)},
            pulls={MIDDLE: (CAP_MERGED,)},
            own={BOTTOM: (COUNT, COUNT_REBASED), MIDDLE: (CAP,)},
        ),
        Branches(
            name='with-an-old-copy-of-the-work-below',
            commits={BOTTOM: (CAP_MERGE, CAP, COUNT, COUNT_AMENDED), **above},
            pulls={MIDDLE: (CAP_MERGED_WITH_A_COPY,)},
            own={BOTTOM: (COUNT_AMENDED,), MIDDLE: (CAP,)},
        ),
        Branches(
            name='from-the-top-down',
            commits={
                BOTTOM: (CAP_MERGE, LOG_MERGE, LOG, CAP, COUNT),
                MIDDLE: (LOG_MERGE, LOG, CAP, COUNT),
                TOP: (LOG, CAP, COUNT),
            },
            pulls={
                MIDDLE: (
                    CAP_MERGED.replace_with(commits=(PULLED_CAP, PULLED_LOG, PULLED_LOG_MERGE)),
                ),
                TOP: (create_pull(MIDDLE, commits=(PULLED_LOG,), merge='log-merge'),),
            },
            own={**own, TOP: (LOG,)},
        ),
        Branches(
            name='past-the-one-between-that-was-squashed',
            commits={
                BOTTOM: (LOG_MERGE, LOG, CAP, CAP_MERGE, COUNT),
                MIDDLE: (CAP, COUNT),
                TOP: (LOG, CAP, COUNT),
            },
            pulls={
                MIDDLE: (CAP_MERGED,),
                TOP: (create_pull(BOTTOM, commits=(PULLED_CAP, PULLED_LOG), merge='log-merge'),),
            },
            own={**own, TOP: (LOG,)},
        ),
    )
    return pytest.mark.parametrize('branches', as_params(branches))


class TestCommitPolicy:
    @branches_cases()
    def test_each_commit_counts_for_the_ticket_it_was_written_for(self, branches: Branches) -> None:
        assert branches.share_out() == branches.own

    @merged_branches_cases()
    def test_work_merged_into_the_branch_below_stays_with_the_ticket_above(
        self, branches: Branches
    ) -> None:
        assert branches.share_out() == branches.own

    def test_a_ticket_without_a_plan_has_no_commits(self) -> None:
        policy = Branches(name='', commits={TOP: (LOG,)}, own={}).policy
        unplanned = policy.stack.tickets[-1]
        plans = {slug: policy.stack.plans[slug] for slug in (BOTTOM, MIDDLE)}
        stack = WorktreeStack(epic=policy.stack.epic, tickets=policy.stack.tickets, plans=plans)

        without = CommitPolicy(stack=stack, landing=policy.landing, copies=policy.copies)

        assert without.list_own(unplanned) == ()
