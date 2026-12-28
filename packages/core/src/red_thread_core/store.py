"""The source tree a citation points into, the page store, and the files both read and write."""

import shutil
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import PurePath
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from red_thread_core.errors import FileAccessError, SymlinkedPageError

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path

    from red_thread_core.errors import FileAccess

DOCUMENT_ENCODING = 'utf-8-sig'
LOSSLESS = 'surrogateescape'


@runtime_checkable
class SourceTree(Protocol):
    def get_head(self) -> str | None: ...

    def list_files(self) -> tuple[str, ...]: ...

    def is_outside(self, path: str) -> bool: ...

    def read_lines(self, path: str) -> tuple[str, ...] | None: ...

    def exclude(self, pattern: str) -> None: ...


@runtime_checkable
class Notices(Protocol):
    def warn(self, text: str) -> None: ...


@dataclass(slots=True, kw_only=True, frozen=True)
class ErrorStreamNotices:
    def warn(self, text: str) -> None:
        print(text, file=sys.stderr)


@contextmanager
def guard_access(path: Path, access: FileAccess) -> Generator[None]:
    try:
        yield
    except OSError as error:
        reason = error.strerror or str(error)
        raise FileAccessError(path=path, access=access, reason=reason) from error


def read_document(path: Path) -> str:
    with guard_access(path, 'read'):
        return path.read_text(encoding=DOCUMENT_ENCODING)


def append_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8') as target:
        target.write(text)


def create_exclusive(path: Path, text: str) -> FileExistsError | None:
    with guard_access(path, 'written'):
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open('x', encoding='utf-8') as target:
                target.write(text)
        except FileExistsError as error:
            return error
    return None


@dataclass(slots=True, kw_only=True, frozen=True)
class GitSourceTree:
    root: Path
    notices: Notices = field(default_factory=ErrorStreamNotices)

    def run_git(self, *arguments: str) -> str | None:
        git = shutil.which('git')
        if git is None:
            return None
        command = [git, '-C', str(self.root), *arguments]
        finished = subprocess.run(command, capture_output=True, errors=LOSSLESS, check=False)  # noqa: S603  the command is git's resolved path with fixed arguments, and no ledger text reaches it
        if finished.returncode != 0:
            return None
        return finished.stdout.strip()

    def get_head(self) -> str | None:
        return self.run_git('rev-parse', 'HEAD') or None

    def list_files(self) -> tuple[str, ...]:
        listed = self.run_git('ls-files', '-z') or ''
        return tuple(filter(None, listed.split('\0')))

    def is_outside(self, path: str) -> bool:
        target = self.root.joinpath(path)
        return target.exists() and not target.resolve().is_relative_to(self.root.resolve())

    def read_lines(self, path: str) -> tuple[str, ...] | None:
        target = self.root.joinpath(path)
        if self.is_outside(path) or not target.is_file():
            return None

        with guard_access(target, 'read'):
            text = target.read_text(encoding='utf-8', errors='replace')
        if not text:
            return ()
        return tuple(text.removesuffix('\n').split('\n'))

    def add_exclusion(self, path: Path, pattern: str) -> None:
        with guard_access(path, 'written'):
            existing = path.read_text(encoding='utf-8', errors='replace') if path.is_file() else ''
            if pattern in existing.split('\n'):
                return

            gap = '\n' if existing and not existing.endswith('\n') else ''
            append_text(path, f'{gap}{pattern}\n')

    def exclude(self, pattern: str) -> None:
        located = self.run_git('rev-parse', '--git-path', 'info/exclude')
        if located is None:
            return

        is_link = self.root.joinpath(pattern).is_symlink()
        named = pattern.removesuffix('/') if is_link else pattern
        try:
            self.add_exclusion(self.root.joinpath(located), named)
        except FileAccessError as error:
            self.notices.warn(
                f"{error}. {named} was not added to git's exclude file, so keep it out of commits."
            )


@runtime_checkable
class PageStore(Protocol):
    def write(self, name: str, text: str) -> Path: ...


@dataclass(slots=True, kw_only=True, frozen=True)
class DirectoryPageStore:
    directory: Path
    home: str = ''

    def find_link(self, page: PurePath) -> Path | None:
        steps = (self.directory.joinpath(step) for step in (page, *page.parents) if step.name)
        return next((step for step in steps if step.is_symlink()), None)

    def write(self, name: str, text: str) -> Path:
        page = PurePath(self.home, name)
        target = self.directory.joinpath(page)
        if link := self.find_link(page):
            raise SymlinkedPageError(page=target, link=link)

        with guard_access(target, 'written'):
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding='utf-8')
        return target
