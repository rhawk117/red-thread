"""Who dispatches whom, and what the roster hook does about it."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from tests.params import as_params

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet

LEAD = 'red-thread:research-lead'
SKEPTIC = 'red-thread:devils-advocate'
DRAFTER = 'red-thread:blueprint'
MATCHMAKER = 'red-thread:matchmaker'
SCOUTS = (
    'red-thread:swarm:code-sense',
    'red-thread:swarm:code-lens',
    'red-thread:swarm:web-head',
    'red-thread:swarm:lab-rat',
)
SILENT = (*SCOUTS, SKEPTIC, DRAFTER, MATCHMAKER)


@dataclass(slots=True, kw_only=True, frozen=True)
class Pairing:
    name: str
    caller: str | None
    callee: object
    marks: tuple[pytest.MarkDecorator, ...] = ()


def allowed_pairing_params() -> list[ParameterSet]:
    by_the_lead = [
        Pairing(name=f'lead-to-{scout.removeprefix("red-thread:")}', caller=LEAD, callee=scout)
        for scout in SCOUTS
    ]
    by_the_primary = [
        Pairing(name=f'primary-to-{agent.removeprefix("red-thread:")}', caller=None, callee=agent)
        for agent in (LEAD, SKEPTIC, DRAFTER, MATCHMAKER, *SCOUTS)
    ]
    untouched = [
        Pairing(name='lead-to-an-agent-outside-the-plugin', caller=LEAD, callee='general-purpose'),
        Pairing(name='lead-to-another-plugin', caller=LEAD, callee='other-plugin:devils-advocate'),
        Pairing(name='lead-to-a-bare-name', caller=LEAD, callee='devils-advocate'),
        Pairing(name='outside-caller-to-the-lead', caller='general-purpose', callee=LEAD),
        Pairing(
            name='other-plugin-caller-to-a-scout', caller='other:research-lead', callee=SKEPTIC
        ),
    ]
    respelled = [
        Pairing(name='capitals-to-a-scout', caller=LEAD, callee='Red-Thread:Swarm:Code-Lens'),
        Pairing(name='underscores-to-a-scout', caller=LEAD, callee='red_thread:swarm:code_lens'),
        Pairing(name='lead-in-capitals', caller='Red-Thread:Research_Lead', callee=SCOUTS[0]),
    ]
    pairings = (*by_the_lead, *by_the_primary, *untouched, *respelled)
    return as_params(pairings)


def refused_pairing_params() -> list[ParameterSet]:
    by_the_lead = [
        Pairing(name='lead-to-another-lead', caller=LEAD, callee=LEAD),
        Pairing(name='lead-to-the-skeptic', caller=LEAD, callee=SKEPTIC),
        Pairing(name='lead-to-the-drafter', caller=LEAD, callee=DRAFTER),
        Pairing(name='lead-to-the-matchmaker', caller=LEAD, callee=MATCHMAKER),
        Pairing(name='lead-to-an-unknown-plugin-agent', caller=LEAD, callee='red-thread:nobody'),
        Pairing(name='lead-under-its-bare-name', caller='research-lead', callee=SKEPTIC),
    ]
    by_the_silent = [
        Pairing(
            name=f'{agent.removeprefix("red-thread:")}-to-a-scout', caller=agent, callee=SCOUTS[0]
        )
        for agent in SILENT
    ]
    pairings = (*by_the_lead, *by_the_silent)
    return as_params(pairings)


def respelled_skeptic_params() -> list[ParameterSet]:
    pairings = (
        Pairing(name='capitals', caller=LEAD, callee='Red-Thread:Devils-Advocate'),
        Pairing(name='underscores', caller=LEAD, callee='red_thread:devils_advocate'),
        Pairing(name='spaces', caller=LEAD, callee=' red thread:devils advocate'),
        Pairing(name='caller-in-capitals', caller='RED-THREAD:RESEARCH-LEAD', callee=SKEPTIC),
        Pairing(name='caller-with-an-underscore', caller='research_lead', callee=SKEPTIC),
    )
    return as_params(pairings)


def unreadable_input_params() -> list[ParameterSet]:
    return [
        pytest.param('', id='empty'),
        pytest.param('not json', id='not-json'),
        pytest.param('[1, 2]', id='a-list'),
        pytest.param('{"agent_type": "red-thread:research-lead"}', id='no-tool-input'),
        pytest.param(
            '{"agent_type": "red-thread:research-lead", "tool_input": "text"}',
            id='tool-input-is-text',
        ),
        pytest.param(
            '{"agent_type": 7, "tool_input": {"subagent_type": ["red-thread:devils-advocate"]}}',
            id='names-are-not-text',
        ),
    ]
