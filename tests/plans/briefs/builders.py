"""Tickets and briefs the brief tests share: one sound cut, and the changes that break it."""

from typing import TYPE_CHECKING, Any

from red_thread_core.lines import Line
from red_thread_plans.briefs.domain import Brief, BriefFrontmatter, BriefSet, Ticket
from red_thread_plans.domain import Section
from red_thread_plans.issues.schemas import TICKET_SCHEMA, TicketStamp
from red_thread_plans.packaged import load_brief_outline

from tests.plans.document.builders import PLAN_ID, TITLE, fill_plan
from tests.plans.issues.builders import name_issue

if TYPE_CHECKING:
    from pathlib import Path

NUMBER = 1
REVISION = 2
FIRST = 'Count each attempt'
OWNED = 'src/queue.py'
CRITERIA = ('A job that fails five times is not run again.', 'The cap is written to the log.')
AGENT = 'python-agent-tools:pip-squeak'
PROSE = 'The queue counts the attempts of each job.'
SECTIONS = dict.fromkeys(load_brief_outline().sections, PROSE)
WRITTEN = (
    ('meets: []', 'meets: [1]'),
    ('acceptance: []', 'acceptance: ["the sixth run is refused"]'),
    ('verify: null', 'verify: "uv run pytest -q tests/queue"'),
)


def create_ticket(
    *, owns: tuple[str, ...] = (), criteria: tuple[str, ...] = CRITERIA, number: int = NUMBER
) -> Ticket:
    stamp = TicketStamp(
        schema=TICKET_SCHEMA, plan=PLAN_ID, revision=REVISION, branch=PLAN_ID, owns=owns
    )
    return Ticket(issue=name_issue(number), title=TITLE, body=PROSE, stamp=stamp, criteria=criteria)


def create_brief(name: str = 'T1', **changes: Any) -> Brief:
    frontmatter = BriefFrontmatter(
        ticket=NUMBER,
        revision=REVISION,
        task=name,
        title='Count the attempts',
        owns=(OWNED,),
        meets=(1, 2),
        acceptance=('the sixth run is refused',),
        verify='uv run pytest -q tests/queue',
    )
    line = Line(number=1, text=PROSE)
    return Brief(
        name=name,
        frontmatter=frontmatter.replace_with(**changes),
        sections=tuple(Section(title=title, number=1, lines=(line,)) for title in SECTIONS),
    )


def create_cut(*briefs: Brief, ticket: Ticket | None = None) -> BriefSet:
    return BriefSet(ticket=ticket or create_ticket(), briefs=briefs)


def write_brief_file(path: Path, *edits: tuple[str, str]) -> None:
    text = fill_plan(path.read_text(encoding='utf-8'), SECTIONS)
    for old, new in (*WRITTEN, *edits):
        assert old in text, f'{path} does not hold {old!r}'
        text = text.replace(old, new, 1)
    path.write_text(text, encoding='utf-8')
