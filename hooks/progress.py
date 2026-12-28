# /// script
# requires-python = ">=3.14"
# ///
"""Hook that logs when a brief is handed to its agent, and when that agent starts and stops.

A dispatch counts when a line of its prompt starts with "Do the task in" and the path of a brief
under .red-thread/briefs/. Only the order to check out a commit may stand before it. So a prompt
that quotes the sentence does not count, and neither does one to an agent of red-thread's own,
because none of them builds. The events go into events.jsonl beside that brief, one JSON object to
a line, with the time this hook ran. Later starts and stops of the same agent are found by its id
in the logs of the repository's worktrees. The hook decides nothing and prints nothing. On input it
cannot read, or a log it cannot write, it leaves the event out.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import chain
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

LOG = 'events.jsonl'
LOGS = f'.red-thread/briefs/*/{LOG}'
FENCED = re.compile(r'^ {0,3}(`{3}|~{3}).*?(?:^ {0,3}\1|\Z)', re.MULTILINE | re.DOTALL)
HANDED_OUT = re.compile(
    r'^ {0,3}(?:Run `git checkout --detach [^`\n]+` first[.,:]?\s+)?Do the task in [`\'"]?'
    r'(?P<home>/[^\n]*?/\.red-thread/briefs/[^/\n]+)/(?P<task>T[1-9]\d*)\.md(?![\w/])',
    re.MULTILINE,
)
DISPATCHES = {
    'PreToolUse': 'handed_out',
    'PostToolUse': 'launched',
    'PostToolUseFailure': 'failed',
}
TURNS = {'SubagentStart': 'resumed', 'SubagentStop': 'returned'}
WORKTREE = 'worktree '
GIT_SECONDS = 5
OWN_AGENTS = 'red-thread:'
LINE_END = b'\n'
APPENDING = os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW


@dataclass(slots=True, kw_only=True, frozen=True)
class Assignment:
    log: Path
    task: str


@dataclass(slots=True, kw_only=True, frozen=True)
class Sighting:
    assignment: Assignment
    event: str
    agent: str
    agent_id: str

    @property
    def line(self) -> str:
        now = datetime.now(UTC).isoformat(timespec='seconds')
        fields = {'at': now, 'event': self.event, 'task': self.assignment.task}
        return f'{json.dumps({**fields, "agent": self.agent, "agent_id": self.agent_id})}\n'


def read_payload(text: str) -> object:
    try:
        return json.loads(text)
    except ValueError, RecursionError:
        return None


def read_field(record: object, key: str) -> object:
    return record.get(key) if isinstance(record, dict) else None


def read_text(record: object, key: str) -> str:
    value = read_field(record, key)
    return value if isinstance(value, str) else ''


def find_handed_out(prompt: str) -> Assignment | None:
    named = HANDED_OUT.search(FENCED.sub('', prompt))
    if named is None or not Path(named['home'], f'{named["task"]}.md').is_file():
        return None

    return Assignment(log=Path(named['home'], LOG), task=named['task'])


def list_worktrees(directory: str) -> tuple[Path, ...]:
    git = shutil.which('git')
    if git is None or not directory:
        return ()

    command = [git, '-C', directory, 'worktree', 'list', '--porcelain']
    listed = subprocess.run(  # noqa: S603  the command is git's resolved path with fixed arguments
        command, capture_output=True, text=True, check=False, timeout=GIT_SECONDS
    )
    lines = listed.stdout.splitlines()
    return tuple(Path(line.removeprefix(WORKTREE)) for line in lines if line.startswith(WORKTREE))


def list_logs(directories: tuple[str, ...]) -> Iterator[Path]:
    roots = dict.fromkeys(chain.from_iterable(map(list_worktrees, directories)))
    return chain.from_iterable(root.glob(LOGS) for root in roots)


def read_lines(log: Path) -> list[str]:
    try:
        return log.read_text(encoding='utf-8', errors='replace').splitlines()
    except OSError:
        return []


def find_in_log(log: Path, agent_id: str) -> Assignment | None:
    events = map(read_payload, read_lines(log))
    tasks = (
        read_text(event, 'task') for event in events if read_text(event, 'agent_id') == agent_id
    )
    task = next(tasks, '')
    return Assignment(log=log, task=task) if task else None


def find_dispatch(payload: object) -> Sighting | None:
    tool_input = read_field(payload, 'tool_input')
    assignment = find_handed_out(read_text(tool_input, 'prompt'))
    event = DISPATCHES.get(read_text(payload, 'hook_event_name'))
    if assignment is None or event is None or read_text(payload, 'agent_id'):
        return None

    agent = read_text(tool_input, 'subagent_type')
    if agent.casefold().startswith(OWN_AGENTS):
        return None

    response = read_field(payload, 'tool_response')
    has_ended = read_text(response, 'status') == 'completed'
    return Sighting(
        assignment=assignment,
        event='returned' if has_ended else event,
        agent=agent,
        agent_id=read_text(response, 'agentId'),
    )


def find_turn(payload: object) -> Sighting | None:
    event = TURNS.get(read_text(payload, 'hook_event_name'))
    agent_id = read_text(payload, 'agent_id')
    if event is None or not agent_id:
        return None

    directories = (os.environ.get('CLAUDE_PROJECT_DIR', ''), read_text(payload, 'cwd'))
    found = (find_in_log(log, agent_id) for log in list_logs(directories))
    assignment = next(filter(None, found), None)
    if assignment is None:
        return None

    agent = read_text(payload, 'agent_type')
    return Sighting(assignment=assignment, event=event, agent=agent, agent_id=agent_id)


def has_torn_line(descriptor: int) -> bool:
    size = os.fstat(descriptor).st_size
    return size > 0 and os.pread(descriptor, 1, size - 1) != LINE_END


def append(sighting: Sighting) -> None:
    descriptor = os.open(sighting.assignment.log, APPENDING, 0o644)
    with os.fdopen(descriptor, 'ab') as log:
        start = LINE_END if has_torn_line(descriptor) else b''
        log.write(start + sighting.line.encode())


def main() -> int:
    payload = read_payload(sys.stdin.read())
    with suppress(OSError, subprocess.SubprocessError):
        if sighting := find_dispatch(payload) or find_turn(payload):
            append(sighting)

    return 0


if __name__ == '__main__':
    raise SystemExit(main())
