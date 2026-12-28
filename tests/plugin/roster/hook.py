"""Runs the roster hook as Claude Code does: one JSON payload on standard input."""

import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING

from tests.casefile.launcher.children import ChildRunner
from tests.codec import JSON, decode_json
from tests.plugin.wiring import HookWiring

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from tests.casefile.launcher.children import Finished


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
    def wiring(self) -> HookWiring:
        return HookWiring(root=self.root)

    def send(self, text: str) -> Finished:
        return ChildRunner(cwd=self.root).run(sys.executable, str(self.script), stdin=text)

    def send_as_wired(self, text: str, env: Mapping[str, str] | None = None) -> Finished:
        command = self.wiring.find_command('PreToolUse', self.script)
        return ChildRunner(cwd=self.root, env=env).run(*command, stdin=text)

    def dispatch(self, caller: str | None, callee: object) -> Finished:
        return self.send(JSON.encode_text(create_payload(caller, callee)))


def read_decision(finished: Finished) -> dict[str, str]:
    return decode_json(finished.out, dict[str, dict[str, str]])['hookSpecificOutput']
