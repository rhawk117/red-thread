"""The plan and epic files as their owner edits them: written, accepted, revised and done."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from tests.plans.document.builders import SOUND_SECTIONS, fill_plan
from tests.plans.epics.builders import create_fields, fill_epic

if TYPE_CHECKING:
    from pathlib import Path

    from tests.plans.commands.cli import EpicHarness, PlanHarness

BOTTOM = 'count-attempts'
TOP = 'cap-attempts'
BOTTOM_TITLE = 'Count the attempts of each job'
TOP_TITLE = 'Cap the attempts of each job'
NO_ISSUE = 'issue: null'
ISSUE = 'issue: '
ACCEPTED = ('status: draft', 'status: accepted')
DONE = ('status: accepted', 'status: done')
LIT = ('lights: null', "lights: 'on'")
REVISED = ('revision: 1', 'revision: 2')
DECISION = {'kind': 'decision', 'text': 'cap each job at five attempts', 'source': 'user'}


def edit_record(path: Path, *edits: tuple[str, str]) -> None:
    text = path.read_text(encoding='utf-8')
    for old, new in edits:
        assert old in text, f'{path} does not hold {old!r}'
        text = text.replace(old, new, 1)
    path.write_text(text, encoding='utf-8')


def write_issue(path: Path, url: str) -> None:
    edit_record(path, (NO_ISSUE, f'{ISSUE}{url}'))


def read_issue(path: Path) -> str:
    lines = path.read_text(encoding='utf-8').splitlines()
    return next(line for line in lines if line.startswith(ISSUE)).removeprefix(ISSUE)


def write_plan(path: Path) -> None:
    text = fill_plan(path.read_text(encoding='utf-8'), SOUND_SECTIONS)
    path.write_text(text, encoding='utf-8')


def open_accepted_plan(planner: PlanHarness, case: Path, title: str) -> Path:
    plan = planner.open(case.name, title=title)
    write_plan(plan)
    edit_record(plan, ACCEPTED, LIT)
    return plan


def drop_ticket(epic: Path, plan: Path, reason: str) -> None:
    named = f'plan: {plan.parent.name}\n'
    edit_record(epic, (f'{named}dropped: null', f'{named}dropped: {reason}'))


@dataclass(slots=True, kw_only=True, frozen=True)
class StackedEpic:
    epic: Path
    bottom: Path
    top: Path

    @property
    def records(self) -> tuple[Path, ...]:
        return self.epic, self.bottom, self.top


def open_stacked_epic(epics: EpicHarness, planner: PlanHarness, case: Path) -> StackedEpic:
    epic = epics.open(case.name)
    bottom = open_accepted_plan(planner, case, BOTTOM_TITLE)
    top = open_accepted_plan(planner, case, TOP_TITLE)
    for plan in (bottom, top):
        edit_record(plan, ('epic: null', f'epic: {epic.parent.name}'))
    tickets = {
        TOP: create_fields(after=(BOTTOM,), plan=top.parent.name),
        BOTTOM: create_fields(
            delivers='Each job carries its number of attempts.', plan=bottom.parent.name
        ),
    }
    epic.write_text(fill_epic(epic.read_text(encoding='utf-8'), tickets), encoding='utf-8')
    edit_record(epic, ACCEPTED)
    return StackedEpic(epic=epic, bottom=bottom, top=top)
