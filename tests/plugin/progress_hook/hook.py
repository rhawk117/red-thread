"""Runs the progress hook as Claude Code does, for briefs in a repository, and reads its log."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from red_thread_plans.progress.domain import EVENT_FILE
from red_thread_plans.progress.schemas import read_events

from tests.casefile.launcher.children import ChildRunner
from tests.codec import JSON
from tests.plans.document.builders import PLAN_ID
from tests.plugin.wiring import HookWiring

if TYPE_CHECKING:
    from red_thread_plans.progress.domain import BriefEvent

    from tests.casefile.launcher.children import Finished
    from tests.casefile.ledger.git_repository import GitRepository

type Payload = dict[str, object]

HOME = Path('.red-thread/briefs', PLAN_ID)
CODER = 'python-agent-tools:pip-squeak'
AGENT_ID = 'a1b2c3'


def write_prompt(brief: Path) -> str:
    return f'Do the task in {brief}. Read that file first.'


def create_dispatch(
    event: str, prompt: object, status: str | None = None, agent: str = CODER
) -> Payload:
    tool_input = {'description': 'Count', 'prompt': prompt, 'subagent_type': agent}
    payload: Payload = {'hook_event_name': event, 'tool_name': 'Agent', 'tool_input': tool_input}
    if status is not None:
        payload['tool_response'] = {'status': status, 'agentId': AGENT_ID}
    return payload


def create_turn(event: str, cwd: Path, agent_id: str = AGENT_ID) -> Payload:
    return {
        'hook_event_name': event,
        'agent_id': agent_id,
        'agent_type': CODER,
        'cwd': str(cwd),
    }


@dataclass(slots=True, kw_only=True, frozen=True)
class BriefedTree:
    repository: GitRepository

    @property
    def root(self) -> Path:
        return self.repository.root

    @property
    def log(self) -> Path:
        return self.root.joinpath(HOME, EVENT_FILE)

    def write_brief(self, name: str = 'T1') -> Path:
        brief = HOME.joinpath(f'{name}.md')
        self.repository.write(str(brief), 'the brief')
        return self.root.joinpath(brief)

    def read(self) -> tuple[BriefEvent, ...]:
        text = self.log.read_text(encoding='utf-8')
        events = read_events(JSON, text)
        assert len(events) == len(text.splitlines()), text
        return events

    def list_events(self) -> list[str]:
        return [event.event for event in self.read()]


@dataclass(slots=True, kw_only=True, frozen=True)
class ProgressHook:
    root: Path
    project: Path

    @property
    def script(self) -> Path:
        return self.root.joinpath('hooks', 'progress.py')

    @property
    def wiring(self) -> HookWiring:
        return HookWiring(root=self.root)

    def create_runner(self, **changes: str) -> ChildRunner:
        env = {**os.environ, 'CLAUDE_PROJECT_DIR': str(self.project), **changes}
        return ChildRunner(cwd=self.root, env=env)

    def send_text(self, text: str) -> Finished:
        return self.create_runner().run(sys.executable, str(self.script), stdin=text)

    def send(self, *payloads: Payload) -> None:
        for payload in payloads:
            finished = self.send_text(JSON.encode_text(payload))
            assert (finished.code, finished.out, finished.err) == (0, '', '')

    def send_as_wired(self, event: str, payload: Payload, **changes: str) -> Finished:
        command = self.wiring.find_command(event, self.script)
        return self.create_runner(**changes).run(*command, stdin=JSON.encode_text(payload))
