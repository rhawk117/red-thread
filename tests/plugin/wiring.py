"""hooks/hooks.json as Claude Code reads it: the events that run a script, and the command."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from tests.codec import decode_json

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

PLUGIN_ROOT = '${CLAUDE_PLUGIN_ROOT}'

type Group = dict[str, Any]


@dataclass(slots=True, kw_only=True, frozen=True)
class HookWiring:
    root: Path

    @property
    def groups(self) -> dict[str, list[Group]]:
        text = self.root.joinpath('hooks', 'hooks.json').read_text(encoding='utf-8')
        return decode_json(text, dict[str, Any])['hooks']

    def create_command(self, hook: dict[str, Any]) -> tuple[str, ...]:
        arguments = (argument.replace(PLUGIN_ROOT, str(self.root)) for argument in hook['args'])
        return (hook['command'], *arguments)

    def list_commands(self, group: Group, script: Path) -> Iterator[tuple[str, ...]]:
        commands = map(self.create_command, group['hooks'])
        return (command for command in commands if command[-1] == str(script))

    def find_matchers(self, script: Path) -> dict[str, list[str | None]]:
        matchers = {
            event: [
                group.get('matcher') for group in groups if any(self.list_commands(group, script))
            ]
            for event, groups in self.groups.items()
        }
        return {event: named for event, named in matchers.items() if named}

    def find_command(self, event: str, script: Path) -> tuple[str, ...]:
        (command,) = (
            command for group in self.groups[event] for command in self.list_commands(group, script)
        )
        return command
