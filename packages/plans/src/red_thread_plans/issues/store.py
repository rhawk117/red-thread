"""GitHub as the publisher reads it: issues and pull requests through gh, and nothing written."""

import asyncio
import os
import shlex
import shutil
from asyncio.subprocess import PIPE
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from red_thread_core.codec import create_json_codec
from red_thread_core.errors import MalformedDocumentError

from red_thread_plans.issues.domain import PullRequest, Repository, TrackedIssue
from red_thread_plans.issues.errors import GhAnswerError, GhFailedError, MissingGhError

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from red_thread_core.codec import Codec

GH = 'gh'
ISSUE_FIELDS = 'url,title,body,state,parent,blockedBy'
PULL_FIELDS = 'url,state,baseRefName,mergedAt,isCrossRepository'
REPOSITORY_FIELDS = 'defaultBranchRef'
FORCED_STYLE = frozenset({'CLICOLOR_FORCE', 'GH_FORCE_TTY'})


@runtime_checkable
class PullList(Protocol):
    def list_pulls(self, branch: str) -> tuple[PullRequest, ...]: ...


@runtime_checkable
class IssueTracker(PullList, Protocol):
    def find_issue(self, url: str) -> TrackedIssue: ...

    def get_default_branch(self) -> str: ...


@dataclass(slots=True, kw_only=True, frozen=True)
class GhIssueTracker:
    root: Path
    program: str = GH
    pull_fields: str = PULL_FIELDS
    codec: Codec = field(default_factory=create_json_codec)
    environment: Mapping[str, str] = field(default_factory=os.environ.copy)

    @property
    def plain_environment(self) -> dict[str, str]:
        held = self.environment.items()
        return {name: value for name, value in held if name not in FORCED_STYLE}

    async def run(self, program: str, arguments: tuple[str, ...]) -> bytes:
        child = await asyncio.create_subprocess_exec(
            program,
            *arguments,
            cwd=self.root,
            env=self.plain_environment,
            stdout=PIPE,
            stderr=PIPE,
        )
        out, err = await child.communicate()
        if child.returncode != 0:
            command = shlex.join((GH, *arguments))
            raise GhFailedError(command=command, reason=err.decode(errors='replace').strip())

        return out

    def read[T](self, shape: type[T], *arguments: str) -> T:
        program = shutil.which(self.program)
        if program is None:
            raise MissingGhError(program=self.program)

        decoded = self.codec.decode(asyncio.run(self.run(program, arguments)), shape)
        if isinstance(decoded, MalformedDocumentError):
            raise GhAnswerError(command=shlex.join((GH, *arguments)), reason=decoded.reason)

        return decoded

    def find_issue(self, url: str) -> TrackedIssue:
        return self.read(TrackedIssue, 'issue', 'view', url, '--json', ISSUE_FIELDS)

    def list_pulls(self, branch: str) -> tuple[PullRequest, ...]:
        chosen = ('--state=all', f'--head={branch}')
        return self.read(tuple[PullRequest, ...], 'pr', 'list', *chosen, '--json', self.pull_fields)

    def get_default_branch(self) -> str:
        viewed = self.read(Repository, 'repo', 'view', '--json', REPOSITORY_FIELDS)
        return viewed.default_branch_ref.name
