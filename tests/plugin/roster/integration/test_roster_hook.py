"""hooks/roster.py and its wiring in hooks/hooks.json, run as a child process."""

import shutil
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.codec import JSON
from tests.plugin.roster.cases import (
    LEAD,
    SCOUTS,
    SKEPTIC,
    allowed_pairing_params,
    refused_pairing_params,
    respelled_skeptic_params,
    unreadable_input_params,
)
from tests.plugin.roster.hook import create_payload, read_decision

if TYPE_CHECKING:
    from tests.plugin.roster.cases import Pairing
    from tests.plugin.roster.hook import RosterHook

AGENTS_ROOT = Path(__file__).parents[4].joinpath('agents')
AGENT_NAMES = sorted(
    ':'.join(path.relative_to(AGENTS_ROOT).with_suffix('').parts)
    for path in AGENTS_ROOT.rglob('*.md')
)


def allowed_pairing_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('pairing', allowed_pairing_params())


def refused_pairing_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('pairing', refused_pairing_params())


def respelled_skeptic_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('pairing', respelled_skeptic_params())


def unreadable_input_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('text', unreadable_input_params())


def agent_file_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('agent', [pytest.param(name, id=name) for name in AGENT_NAMES])


class TestRosterHook:
    @allowed_pairing_cases()
    def test_a_dispatch_inside_the_roster_or_outside_the_plugin_is_left_alone(
        self, roster_hook: RosterHook, pairing: Pairing
    ) -> None:
        finished = roster_hook.dispatch(pairing.caller, pairing.callee)

        assert (finished.code, finished.out, finished.err) == (0, '', '')

    @refused_pairing_cases()
    def test_a_dispatch_outside_the_roster_is_denied(
        self, roster_hook: RosterHook, pairing: Pairing
    ) -> None:
        finished = roster_hook.dispatch(pairing.caller, pairing.callee)

        decision = read_decision(finished)
        assert (finished.code, finished.err) == (0, '')
        assert decision['hookEventName'] == 'PreToolUse'
        assert decision['permissionDecision'] == 'deny'
        assert str(pairing.callee) in decision['permissionDecisionReason']

    @respelled_skeptic_cases()
    def test_another_spelling_of_a_name_is_denied_the_same_way(
        self, roster_hook: RosterHook, pairing: Pairing
    ) -> None:
        finished = roster_hook.dispatch(pairing.caller, pairing.callee)

        assert finished == roster_hook.dispatch(LEAD, SKEPTIC)
        assert read_decision(finished)['permissionDecision'] == 'deny'

    def test_the_lead_is_told_whom_it_may_dispatch(self, roster_hook: RosterHook) -> None:
        reason = read_decision(roster_hook.dispatch(LEAD, SKEPTIC))['permissionDecisionReason']

        assert all(scout in reason for scout in SCOUTS)
        assert reason.startswith(f'{LEAD} may dispatch only ')

    def test_a_scout_is_told_it_dispatches_nobody(self, roster_hook: RosterHook) -> None:
        reason = read_decision(roster_hook.dispatch(SCOUTS[0], SCOUTS[1]))[
            'permissionDecisionReason'
        ]

        assert reason.startswith(f'{SCOUTS[0]} dispatches no agents')

    @unreadable_input_cases()
    def test_input_the_hook_cannot_read_allows_the_dispatch(
        self, roster_hook: RosterHook, text: str
    ) -> None:
        finished = roster_hook.send(text)

        assert (finished.code, finished.out, finished.err) == (0, '', '')

    @agent_file_cases()
    def test_every_agent_file_has_a_roster(self, roster_hook: RosterHook, agent: str) -> None:
        finished = roster_hook.dispatch(f'red-thread:{agent}', LEAD)

        assert read_decision(finished)['permissionDecision'] == 'deny'


class TestRosterWiring:
    def test_the_hook_runs_before_the_agent_tool_and_nothing_else(
        self, roster_hook: RosterHook
    ) -> None:
        wiring = roster_hook.wiring['hooks']

        assert list(wiring) == ['PreToolUse']
        assert [group['matcher'] for group in wiring['PreToolUse']] == ['Agent']

    def test_the_wired_command_denies_a_dispatch_outside_the_roster(
        self, roster_hook: RosterHook
    ) -> None:
        finished = roster_hook.send_as_wired(JSON.encode_text(create_payload(LEAD, SKEPTIC)))

        assert finished.code == 0
        assert read_decision(finished)['permissionDecision'] == 'deny'

    def test_the_wired_command_leaves_a_dispatch_inside_the_roster_alone(
        self, roster_hook: RosterHook
    ) -> None:
        finished = roster_hook.send_as_wired(JSON.encode_text(create_payload(LEAD, SCOUTS[0])))

        assert (finished.code, finished.out) == (0, '')


class TestRosterThatCannotStart:
    payload = JSON.encode_text(create_payload(LEAD, SKEPTIC))

    @pytest.fixture
    def programs(self, tmp_path: Path) -> Path:
        shell = shutil.which('sh')
        if shell is None:
            pytest.skip('the hook needs sh')
        directory = tmp_path.joinpath('bin')
        directory.mkdir()
        directory.joinpath('sh').symlink_to(shell)
        return directory

    @pytest.fixture
    def failing_uv(self, programs: Path) -> Path:
        script = programs.joinpath('uv')
        script.write_text('#!/bin/sh\necho "No interpreter found" >&2\nexit 2\n', encoding='utf-8')
        script.chmod(0o755)
        return programs

    def test_without_uv_the_dispatch_goes_ahead(
        self, roster_hook: RosterHook, programs: Path
    ) -> None:
        finished = roster_hook.send_as_wired(self.payload, {'PATH': str(programs)})

        assert (finished.code, finished.out) == (0, '')

    def test_without_a_python_for_uv_the_dispatch_goes_ahead_and_the_reason_is_printed(
        self, roster_hook: RosterHook, failing_uv: Path
    ) -> None:
        finished = roster_hook.send_as_wired(self.payload, {'PATH': str(failing_uv)})

        assert (finished.code, finished.out) == (0, '')
        assert finished.err == 'No interpreter found\n'
