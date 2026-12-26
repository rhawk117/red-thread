"""Risks written the way a plan holds them: one that is sound, a second one, and their lines."""

from tests.plans.document.builders import fill_section, write_sound_plan
from tests.plans.document.harness import CASE_ID

HEAD_LINE = '- R1: A dropped job leaves no trace.'
SIGNAL = '  - signal: a job leaves the queue with no error'
TASKS = '  - tasks: 1, 2'
HANDLING = '  - handling: mitigate, by the second criterion'
SOUND_RISK = f'{HEAD_LINE}\n{SIGNAL}\n{TASKS}\n{HANDLING}'
SECOND_HEAD = '- R2: The count is lost on a restart.'
SECOND_RISK = f'{SECOND_HEAD}\n{SIGNAL}\n  - tasks: 2\n  - handling: you intervene'


def write_handling(handling: str) -> str:
    return SOUND_RISK.replace(HANDLING, f'  - handling: {handling}')


def write_tasks(tasks: str) -> str:
    return SOUND_RISK.replace(TASKS, f'  - tasks: {tasks}')


def write_risky_plan(body: str) -> str:
    return fill_section(write_sound_plan(CASE_ID), 'Risks', body)
