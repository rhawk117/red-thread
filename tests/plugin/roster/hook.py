"""Runs the roster hook as Claude Code does: one JSON payload on standard input."""

import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from tests.casefile.launcher.children import ChildRunner
from tests.codec import JSON, decode_json

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from tests.casefile.launcher.children import Finished

PLUGIN_ROOT = '${CLAUDE_PLUGIN_ROOT}'


def create_payload(caller: str | None, callee: object) -> dict[str, object]:
    payload: dict[str, object] = {
        'hook_event_name': 'PreToolUse',
        'tool_name': 'Agent',
        'tool_input': {'subagent_type': callee, 'prompt': 'look it up'},
    }
    if caller is not None:
        payload['agent_type'] = caller
    return payload


@dataclass(slots=True, kw_only=True, frozen=True)
class RosterHook:
    root: Path

    @property
    def script(self) -> Path:
        return self.root.joinpath('hooks', 'roster.py')

    @property
    def wiring(self) -> dict[str, Any]:
        text = self.root.joinpath('hooks', 'hooks.json').read_text(encoding='utf-8')
        return decode_json(text, dict[str, Any])

    @property
    def wired_command(self) -> tuple[str, ...]:
        (group,) = self.wiring['hooks']['PreToolUse']
        (hook,) = group['hooks']
        arguments = (argument.replace(PLUGIN_ROOT, str(self.root)) for argument in hook['args'])
        return (hook['command'], *arguments)

    def send(self, text: str) -> Finished:
        return ChildRunner(cwd=self.root).run(sys.executable, str(self.script), stdin=text)

    def send_as_wired(self, text: str, env: Mapping[str, str] | None = None) -> Finished:
        return ChildRunner(cwd=self.root, env=env).run(*self.wired_command, stdin=text)

    def dispatch(self, caller: str | None, callee: object) -> Finished:
        return self.send(JSON.encode_text(create_payload(caller, callee)))


def read_decision(finished: Finished) -> dict[str, str]:
    return decode_json(finished.out, dict[str, dict[str, str]])['hookSpecificOutput']
