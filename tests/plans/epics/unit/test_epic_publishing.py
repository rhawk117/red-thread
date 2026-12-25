"""Publishing an epic: its issue first, then each ticket in stack order, until GitHub is in step."""

from typing import TYPE_CHECKING

import pytest
from red_thread_plans.epics.errors import TicketPlanError
from red_thread_plans.issues.errors import UnacceptedPlanError

from tests.plans.epics.builders import EPIC_ID, TITLE
from tests.plans.epics.memory import EPIC_PATH, FINISHED, create_ticket_plan, name_plan
from tests.plans.issues.builders import name_issue

if TYPE_CHECKING:
    from red_thread_plans.issues.domain import Report, TrackedIssue

    from tests.plans.epics.memory import MemoryEpic

STACK_ORDER = ['count-attempts', 'cap-attempts', 'log-attempts', 'write-docs']
EPIC_ISSUE = name_issue(1)


def list_titles(report: Report) -> list[str]:
    flags = (dict(zip(step.command, step.command[1:], strict=False)) for step in report.steps)
    return [held['--title'] for held in flags if '--title' in held]


def list_verbs(report: Report) -> list[str]:
    return [step.command[2] for step in report.steps]


def find_ticket(epic: MemoryEpic, slug: str) -> TrackedIssue:
    issues = epic.tracker.issues.values()
    return next(issue for issue in issues if issue.title == f'Build {slug}')


def list_blockers(epic: MemoryEpic, slug: str) -> set[str]:
    blocked_by = find_ticket(epic, slug).blocked_by.urls
    return {other for other in STACK_ORDER if find_ticket(epic, other).url in blocked_by}


def take_plan(epic: MemoryEpic, slug: str) -> None:
    epic.texts.pop(name_plan(slug))
    epic.edit(EPIC_PATH, (f'plan: {slug}', 'plan: null'))


class TestFirstPublish:
    def test_a_draft_epic_is_refused(self, accepted_epic: MemoryEpic) -> None:
        accepted_epic.edit(EPIC_PATH, ('status: accepted', 'status: draft'))

        with pytest.raises(UnacceptedPlanError) as refused:
            accepted_epic.publisher.publish()

        assert EPIC_ID in refused.value.label

    def test_an_epic_with_no_issue_is_created_first_and_its_tickets_wait_with_a_body(
        self, accepted_epic: MemoryEpic
    ) -> None:
        report = accepted_epic.publisher.publish()

        assert list_titles(report) == [TITLE]
        assert [line.split()[1] for line in report.waiting] == STACK_ORDER
        assert set(accepted_epic.bodies.files) == {
            'epic.md',
            *(f'tickets/{slug}.md' for slug in STACK_ORDER),
        }

    def test_each_ticket_is_then_created_under_the_epic_in_stack_order(
        self, accepted_epic: MemoryEpic
    ) -> None:
        accepted_epic.publish()

        report = accepted_epic.publisher.publish()

        assert list_verbs(report) == ['create'] * len(STACK_ORDER)
        assert list_titles(report) == [f'Build {slug}' for slug in STACK_ORDER]
        assert all(EPIC_ISSUE in step.command for step in report.steps)

    def test_published_tickets_are_blocked_by_the_tickets_below_them(
        self, published_epic: MemoryEpic
    ) -> None:
        assert {slug: list_blockers(published_epic, slug) for slug in STACK_ORDER} == {
            'count-attempts': set(),
            'cap-attempts': {'count-attempts'},
            'log-attempts': {'count-attempts', 'cap-attempts'},
            'write-docs': set(),
        }


class TestTitleOfTheTicketBelow:
    citing = 'Count them (C1.e9)'

    @pytest.fixture
    def citing_epic(self, accepted_epic: MemoryEpic) -> MemoryEpic:
        path = name_plan('count-attempts')
        accepted_epic.edit(path, ('title: Build count-attempts', f'title: {self.citing}'))
        return accepted_epic

    @pytest.mark.regression
    def test_a_finding_id_in_it_is_shown_and_not_looked_up(self, citing_epic: MemoryEpic) -> None:
        citing_epic.publisher.publish()

        body = citing_epic.bodies.files['tickets/cap-attempts.md']
        assert f'on top of "{self.citing}"' in body


class TestTicketsThatWait:
    def test_a_ticket_with_no_plan_waits_and_holds_back_its_stack_alone(
        self, accepted_epic: MemoryEpic
    ) -> None:
        accepted_epic.publish()
        take_plan(accepted_epic, 'cap-attempts')

        report = accepted_epic.publisher.publish()

        assert list_titles(report) == ['Build count-attempts', 'Build write-docs']
        assert [line.split()[1] for line in report.waiting] == ['cap-attempts', 'log-attempts']

    def test_an_accepted_plan_waits_for_the_draft_plan_it_is_stacked_on(
        self, accepted_epic: MemoryEpic
    ) -> None:
        accepted_epic.publish()
        accepted_epic.write_plan(create_ticket_plan('count-attempts', status='draft'))

        report = accepted_epic.publisher.publish()

        assert list_titles(report) == ['Build write-docs']
        assert all('count-attempts' in line for line in report.waiting)

    def test_a_ticket_whose_plan_is_not_sound_is_named(self, accepted_epic: MemoryEpic) -> None:
        accepted_epic.edit(name_plan('cap-attempts'), ('(C1.e1, C1.e2)', ''))

        with pytest.raises(TicketPlanError) as refused:
            accepted_epic.publisher.publish()

        assert refused.value.ticket == 'cap-attempts'


class TestPublishAgain:
    def assert_one_run_brings_it_in_step(self, epic: MemoryEpic, verbs: list[str]) -> None:
        assert list_verbs(epic.publish()) == verbs
        assert epic.publisher.publish().steps == ()

    def test_an_epic_in_step_waits_for_nothing(self, published_epic: MemoryEpic) -> None:
        report = published_epic.publisher.publish()

        assert (report.steps, report.waiting, report.notes) == ((), (), ())

    def test_a_ticket_over_a_done_one_is_cut_from_the_base_again(
        self, published_epic: MemoryEpic
    ) -> None:
        published_epic.edit(name_plan('count-attempts'), FINISHED)

        self.assert_one_run_brings_it_in_step(published_epic, ['edit'])

        assert 'base: main' in find_ticket(published_epic, 'cap-attempts').body
        assert 'base: cap-attempts' in find_ticket(published_epic, 'log-attempts').body

    def test_a_dropped_ticket_is_closed_with_its_reason_and_blocks_no_one(
        self, published_epic: MemoryEpic
    ) -> None:
        published_epic.drop('cap-attempts', 'the queue caps it')
        closing = published_epic.publisher.publish().steps[-1]

        self.assert_one_run_brings_it_in_step(published_epic, ['edit', 'edit', 'edit', 'close'])

        assert {'not planned', 'the queue caps it'} < set(closing.command)
        assert find_ticket(published_epic, 'cap-attempts').is_closed
        assert list_blockers(published_epic, 'log-attempts') == {'count-attempts'}

    def test_a_ticket_dropped_before_it_was_published_needs_no_step(
        self, accepted_epic: MemoryEpic
    ) -> None:
        accepted_epic.publish()
        accepted_epic.drop('write-docs', 'not needed')

        report = accepted_epic.publisher.publish()

        assert list_titles(report) == [f'Build {slug}' for slug in STACK_ORDER[:-1]]
        assert 'close' not in list_verbs(report)

    def test_a_dependency_taken_out_of_the_epic_is_unlinked(
        self, published_epic: MemoryEpic
    ) -> None:
        published_epic.edit(
            EPIC_PATH,
            (
                'after:\n- count-attempts\nplan: log-attempts',
                'after: []\nplan: log-attempts',
            ),
        )

        self.assert_one_run_brings_it_in_step(published_epic, ['edit'])

        assert list_blockers(published_epic, 'log-attempts') == {'cap-attempts'}

    def test_an_issue_closed_by_hand_is_told_and_not_edited(
        self, published_epic: MemoryEpic
    ) -> None:
        issue = find_ticket(published_epic, 'write-docs')
        published_epic.track(issue.replace_with(state='CLOSED', title='Something else'))

        report = published_epic.publisher.publish()

        assert report.steps == ()
        assert [issue.url in note for note in report.notes] == [True]

    def test_a_done_epic_has_nothing_to_publish(self, published_epic: MemoryEpic) -> None:
        published_epic.edit(EPIC_PATH, FINISHED, (TITLE, 'Another title'))

        report = published_epic.publisher.publish()

        assert (report.steps, report.waiting) == ((), ())
        assert EPIC_ID in report.notes[0]
