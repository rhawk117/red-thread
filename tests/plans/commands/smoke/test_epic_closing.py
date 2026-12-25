"""redthread-epic close: a published stack from its first merged pull request to a done epic."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.issues.views import IN_STEP

from tests.params import as_params
from tests.plans.commands.loop import PublishingLoop
from tests.plans.commands.records import (
    BOTTOM,
    DONE,
    TOP,
    edit_record,
    open_stacked_epic,
    read_issue,
)
from tests.plans.epics.builders import BASE
from tests.plans.issues.hub import Pull, list_commands

if TYPE_CHECKING:
    from pathlib import Path

    from tests.casefile.commands.cli import CliRun
    from tests.casefile.launcher.children import ChildRunner
    from tests.plans.commands.cli import EpicHarness, PlanHarness
    from tests.plans.commands.records import StackedEpic
    from tests.plans.issues.hub import FakeHub

TOP_MERGED_AT = '2026-12-01T10:00:00Z'
BOTTOM_MERGED_AT = '2026-12-02T10:00:00Z'


@dataclass(slots=True, kw_only=True, frozen=True)
class EpicRefusal:
    name: str
    command: str
    reason: str
    edits: tuple[tuple[str, str], ...] = ()
    marks: tuple[pytest.MarkDecorator, ...] = ()


def epic_refusal_cases() -> pytest.MarkDecorator:
    draft = (('status: accepted', 'status: draft'),)
    refusals = (
        EpicRefusal(name='publish-draft', command='publish', edits=draft, reason='is a draft'),
        EpicRefusal(name='close-draft', command='close', edits=draft, reason='is a draft'),
        EpicRefusal(name='close-unpublished', command='close', reason='has no issue to close'),
    )
    return pytest.mark.parametrize('refusal', as_params(refusals))


@pytest.fixture
def stacked(epics: EpicHarness, planner: PlanHarness, grounded: Path) -> StackedEpic:
    return open_stacked_epic(epics, planner, grounded)


@pytest.fixture
def published(
    epics: EpicHarness, hub: FakeHub, runner: ChildRunner, stacked: StackedEpic
) -> PublishingLoop:
    loop = PublishingLoop(line=epics, hub=hub, runner=runner, path=stacked.epic)
    loop.settle('publish')
    return loop


def list_states(loop: PublishingLoop, stacked: StackedEpic) -> list[str]:
    return [loop.hub.find_issue(read_issue(record))['state'] for record in stacked.records]


class TestOneTicketMerged:
    @pytest.fixture
    def top_merged(self, published: PublishingLoop, stacked: StackedEpic) -> PublishingLoop:
        bottom, top = stacked.bottom.parent.name, stacked.top.parent.name
        published.hub.add_pull(Pull(branch=top, base=bottom, merged_at=TOP_MERGED_AT))
        return published

    @pytest.fixture
    def bottom_merged(self, published: PublishingLoop, stacked: StackedEpic) -> PublishingLoop:
        published.hub.add_pull(Pull(branch=stacked.bottom.parent.name, base=BASE))
        return published

    @pytest.fixture
    def bottom_done(self, bottom_merged: PublishingLoop, stacked: StackedEpic) -> PublishingLoop:
        bottom_merged.settle('close')
        edit_record(stacked.bottom, DONE)
        return bottom_merged

    def test_a_ticket_merged_into_the_branch_below_waits_until_that_branch_lands(
        self, top_merged: PublishingLoop, stacked: StackedEpic
    ) -> None:
        printed = top_merged.ask('close')

        assert not list_commands(printed)
        assert f'merged into {stacked.bottom.parent.name}, which has not reached main' in printed

    def test_a_ticket_that_landed_is_closed_while_the_epic_waits_for_the_other(
        self, bottom_merged: PublishingLoop, stacked: StackedEpic
    ) -> None:
        *_, settled = bottom_merged.settle('close')

        assert list_states(bottom_merged, stacked) == ['OPEN', 'CLOSED', 'OPEN']
        assert f'ticket {TOP}: no pull request comes from branch' in settled
        assert 'closes once the issue of every ticket is closed' in settled

    def test_the_ticket_above_a_done_one_is_moved_onto_the_base(
        self, bottom_done: PublishingLoop, stacked: StackedEpic
    ) -> None:
        bottom_done.settle('publish')

        body = bottom_done.hub.find_issue(read_issue(stacked.top))['body']
        assert 'cut from `main`' in body


class TestEveryTicketMerged:
    @pytest.fixture
    def all_merged(self, published: PublishingLoop, stacked: StackedEpic) -> PublishingLoop:
        bottom, top = stacked.bottom.parent.name, stacked.top.parent.name
        published.hub.add_pull(Pull(branch=top, base=bottom, merged_at=TOP_MERGED_AT))
        published.hub.add_pull(Pull(branch=bottom, base=BASE, merged_at=BOTTOM_MERGED_AT))
        return published

    @pytest.fixture
    def all_done(self, all_merged: PublishingLoop, stacked: StackedEpic) -> PublishingLoop:
        all_merged.settle('close')
        for record in stacked.records:
            edit_record(record, DONE)
        return all_merged

    def test_close_leaves_issues_whose_work_landed_as_they_were(
        self, all_merged: PublishingLoop
    ) -> None:
        before = all_merged.hub.read()

        assert len(list_commands(all_merged.ask('close'))) == 2
        assert all_merged.hub.read() == before

    def test_every_issue_ends_closed_and_every_file_to_mark_done_is_named(
        self, all_merged: PublishingLoop, stacked: StackedEpic
    ) -> None:
        *_, settled = all_merged.settle('close')
        root = all_merged.path.parents[3]

        assert list_states(all_merged, stacked) == ['CLOSED', 'CLOSED', 'CLOSED']
        assert f'write status: done in {stacked.epic}' in settled
        assert all(
            f'write status: done in {plan.relative_to(root)}' in settled
            for plan in (stacked.bottom, stacked.top)
        )

    def test_a_closed_epic_marked_done_is_in_step(self, all_done: PublishingLoop) -> None:
        assert all_done.ask('close') == f'{IN_STEP}\n'
        assert not list_commands(all_done.ask('publish'))


class TestRefusals:
    @pytest.fixture
    def unsound(self, stacked: StackedEpic) -> StackedEpic:
        edit_record(stacked.bottom, ('(C1.e1, C1.e2)', ''))
        return stacked

    def ask_edited(self, epics: EpicHarness, epic: Path, refusal: EpicRefusal) -> CliRun:
        edit_record(epic, *refusal.edits)
        return epics.ask(refusal.command, epic)

    @epic_refusal_cases()
    def test_a_refusal_names_its_reason_and_writes_nothing(
        self, epics: EpicHarness, stacked: StackedEpic, refusal: EpicRefusal
    ) -> None:
        result = self.ask_edited(epics, stacked.epic, refusal)

        assert (result.code, result.out) == (1, '')
        assert refusal.reason in result.err
        assert [path.name for path in stacked.epic.parent.iterdir()] == ['epic.md']

    def test_an_unsound_plan_stops_the_publish_and_is_named_with_its_ticket(
        self, epics: EpicHarness, unsound: StackedEpic
    ) -> None:
        result = epics.ask('publish', unsound.epic)

        assert (result.code, result.out) == (1, '')
        assert f'ticket {BOTTOM}, {unsound.bottom}: ' in result.err
        assert 'this criterion names no finding' in result.err
