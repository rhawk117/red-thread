"""The log a hook writes beside the briefs, and what gh and git answer about commits."""

from datetime import datetime
from typing import TYPE_CHECKING

from red_thread_core.dto import DTO
from red_thread_core.errors import MalformedDocumentError

from red_thread_plans.progress.domain import BriefEvent, Commit

if TYPE_CHECKING:
    from red_thread_core.codec import Codec

    from red_thread_plans.issues.domain import PullCommit

HEADS = 'refs/heads/'
FIELD_END = '\0'
COMMIT_END = '\x1e'
LOG_FORMAT = '%H%x00%aI%x00%B%x1e'


class GitRef(DTO, frozen=True, kw_only=True, gc=False):
    ref: str

    @property
    def branch(self) -> str:
        return self.ref.removeprefix(HEADS)


class Authorship(DTO, frozen=True, kw_only=True, gc=False):
    date: datetime


class CommitText(DTO, frozen=True, kw_only=True, gc=False):
    message: str
    author: Authorship


class ComparedCommit(DTO, frozen=True, kw_only=True, gc=False):
    sha: str
    commit: CommitText


class Comparison(DTO, frozen=True, kw_only=True, gc=False):
    commits: tuple[ComparedCommit, ...] = ()


def create_compared_commit(compared: ComparedCommit) -> Commit:
    text = compared.commit
    return Commit(sha=compared.sha, message=text.message, authored_at=text.author.date)


def create_pulled_commit(pulled: PullCommit) -> Commit:
    return Commit(sha=pulled.oid, message=pulled.message, authored_at=pulled.authored_date)


def read_logged_commit(logged: str) -> Commit:
    sha, authored, message = logged.strip().split(FIELD_END, 2)
    return Commit(sha=sha, message=message, authored_at=datetime.fromisoformat(authored))


def read_commit_log(text: str) -> tuple[Commit, ...]:
    return tuple(map(read_logged_commit, filter(str.strip, text.split(COMMIT_END))))


def read_events(codec: Codec, text: str) -> tuple[BriefEvent, ...]:
    decoded = (codec.decode(line, BriefEvent) for line in text.splitlines())
    return tuple(event for event in decoded if not isinstance(event, MalformedDocumentError))
