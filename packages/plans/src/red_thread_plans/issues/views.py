"""A report as text: the commands to run in order, what waits, and what the owner should know."""

import shlex
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

    from red_thread_plans.issues.domain import Report, Step

IN_STEP = 'in step: no command to run'
HELD = 'no command to run now: read what stands below'


def fold(text: str) -> str:
    return ' '.join(text.splitlines())


def write_step(number: int, step: Step) -> str:
    return f'{number}. {fold(step.purpose)}\n   {shlex.join(step.command)}'


def write_list(title: str, items: tuple[str, ...]) -> tuple[str, ...]:
    if not items:
        return ()
    listed = '\n'.join(f'- {fold(item)}' for item in items)
    return (f'{title}:\n{listed}',)


def write_steps(report: Report, root: Path) -> tuple[str, ...]:
    if not report.steps:
        standing = HELD if report.waiting or report.notes else IN_STEP
        return (standing,)
    count = len(report.steps)
    commands = 'command' if count == 1 else 'commands'
    where = f'{count} {commands} to run in this order, from {root}.'
    opening = f'{where} Nothing on GitHub has changed yet.'
    return (opening, *(write_step(number, step) for number, step in enumerate(report.steps, 1)))


def write_report(report: Report, root: Path) -> str:
    return '\n\n'.join((
        *write_steps(report, root),
        *write_list('waiting', report.waiting),
        *write_list('notes', report.notes),
    ))
