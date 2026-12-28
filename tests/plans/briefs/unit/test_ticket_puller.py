"""TicketPuller: what a pull writes down, what it compares, and what a refusal leaves alone."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from red_thread_casefile.services.casefile import EXCLUDED
from red_thread_plans.briefs.errors import (
    ClosedTicketError,
    NotTicketError,
    UnknownIssueError,
)
from red_thread_plans.briefs.schemas import TicketSchema
from red_thread_plans.briefs.services import TicketPuller, read_issue_name
from red_thread_plans.briefs.views import EDITED, write_pulled
from red_thread_plans.issues.errors import GhFailedError
from red_thread_plans.packaged import load_issue_wording

from tests.casefile.ledger.memory import MemorySourceTree
from tests.codec import YAML
from tests.core.timekeeping.clock import DAY_TEXT, FixedClock
from tests.params import as_params
from tests.plans.briefs.memory import MemoryBriefLibrary
from tests.plans.document.builders import CRITERION, PLAN_ID, TITLE
from tests.plans.issues.builders import create_tracked, name_issue, name_pull
from tests.plans.issues.memory import MemoryIssueTracker
from tests.plans.issues.unit.harness import ACCEPTED, create_publisher_harness

if TYPE_CHECKING:
    from red_thread_core.errors import RedThreadError
    from red_thread_plans.issues.domain import TrackedIssue

    from tests.plans.briefs.memory import MemoryBriefShelf

ISSUE = name_issue(1)


@dataclass(slots=True, kw_only=True, frozen=True)
class PullerHarness:
    tracker: MemoryIssueTracker = field(default_factory=MemoryIssueTracker)
    library: MemoryBriefLibrary = field(default_factory=MemoryBriefLibrary)
    tree: MemorySourceTree = field(default_factory=MemorySourceTree)

    @property
    def shelf(self) -> MemoryBriefShelf:
        return self.library.shelves[PLAN_ID]

    @property
    def puller(self) -> TicketPuller:
        return TicketPuller(
            tracker=self.tracker,
            library=self.library,
            tree=self.tree,
            clock=FixedClock(),
            schema=TicketSchema(codec=YAML, wording=load_issue_wording()),
        )

    def pull(self, issue: TrackedIssue) -> str:
        self.tracker.issues[issue.url] = issue
        return write_pulled(self.puller.pull(issue.url))


@dataclass(slots=True, kw_only=True, frozen=True)
class RefusedPull:
    name: str
    issue: TrackedIssue
    error: type[RedThreadError]
    marks: tuple[pytest.MarkDecorator, ...] = ()


def publish_body() -> str:
    harness = create_publisher_harness(*ACCEPTED)
    harness.publisher.publish()
    return harness.body


def refused_pull_cases() -> pytest.MarkDecorator:
    pulls = (
        RefusedPull(
            name='closed',
            issue=create_tracked(body=publish_body(), state='CLOSED'),
            error=ClosedTicketError,
        ),
        RefusedPull(name='not-a-ticket', issue=create_tracked(), error=NotTicketError),
    )
    return pytest.mark.parametrize('refused', as_params(pulls))


def other_name_cases() -> pytest.MarkDecorator:
    names = ('', '0', '01', '#', '--web', '1 2', name_pull(1), f'{ISSUE}#top', '1\n')
    return pytest.mark.parametrize('name', [pytest.param(name, id=repr(name)) for name in names])


@given(number=st.integers(min_value=1), mark=st.sampled_from(('', '#')))
def test_a_number_is_an_issue_with_or_without_its_mark(number: int, mark: str) -> None:
    assert read_issue_name(f'{mark}{number}') == str(number)


@given(number=st.integers(min_value=1))
def test_a_link_is_an_issue_as_it_is(number: int) -> None:
    assert read_issue_name(name_issue(number)) == name_issue(number)


@other_name_cases()
def test_another_name_never_reaches_gh(name: str) -> None:
    assert isinstance(read_issue_name(name), UnknownIssueError)


class TestTicketPuller:
    @pytest.fixture
    def harness(self) -> PullerHarness:
        return PullerHarness()

    @pytest.fixture
    def ticket(self) -> TrackedIssue:
        return create_tracked(title=TITLE, body=publish_body())

    def test_the_ticket_is_written_with_its_issue_and_the_day(
        self, harness: PullerHarness, ticket: TrackedIssue
    ) -> None:
        harness.pull(ticket)

        (text,) = harness.shelf.tickets
        assert f'issue: {ISSUE}' in text
        assert DAY_TEXT in text
        assert CRITERION in text
        assert harness.tree.exclusions == [EXCLUDED]

    def test_a_first_pull_has_nothing_to_compare(
        self, harness: PullerHarness, ticket: TrackedIssue
    ) -> None:
        assert 'last pull' not in harness.pull(ticket)

    def test_the_same_text_again_is_no_change(
        self, harness: PullerHarness, ticket: TrackedIssue
    ) -> None:
        harness.pull(ticket)

        pulled = harness.pull(ticket.replace_with(body=ticket.body.replace('\n', '\r\n')))

        assert 'the ticket is as the last pull read it' in pulled
        assert EDITED not in pulled

    def test_a_change_without_a_revision_is_said_to_be_one(
        self, harness: PullerHarness, ticket: TrackedIssue
    ) -> None:
        harness.pull(ticket)

        pulled = harness.pull(ticket.replace_with(body=ticket.body.replace('five', 'six')))

        assert 'the ticket changed since the last pull, and its revision is still 1' in pulled
        assert EDITED in pulled

    def test_a_ticket_file_nobody_can_read_is_written_again(
        self, harness: PullerHarness, ticket: TrackedIssue
    ) -> None:
        harness.pull(ticket)
        harness.shelf.write_ticket('notes')

        assert 'last pull' not in harness.pull(ticket)
        assert CRITERION in harness.shelf.tickets[-1]

    def test_the_issues_it_waits_for_are_listed(
        self, harness: PullerHarness, ticket: TrackedIssue
    ) -> None:
        above = create_tracked(blocked_by=(name_issue(3), name_issue(2))).blocked_by

        pulled = harness.pull(ticket.replace_with(blocked_by=above))

        assert f'GitHub says it waits for {name_issue(2)}, {name_issue(3)}' in pulled

    @refused_pull_cases()
    def test_a_refused_issue_writes_nothing(
        self, harness: PullerHarness, refused: RefusedPull
    ) -> None:
        with pytest.raises(refused.error):
            harness.pull(refused.issue)

        assert not harness.library.shelves
        assert not harness.tree.exclusions

    def test_an_issue_gh_does_not_find_is_reported_as_gh_says_it(
        self, harness: PullerHarness
    ) -> None:
        with pytest.raises(GhFailedError, match='not found'):
            harness.puller.pull('7')
