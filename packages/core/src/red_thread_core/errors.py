"""The one base every red-thread package's failures derive from, so a CLI can catch them all."""

from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from pathlib import Path

type Format = Literal['json', 'yaml']
type FileAccess = Literal['read', 'written']


class RedThreadError(Exception):
    pass


class MalformedDocumentError(RedThreadError):
    def __init__(self, *, form: Format, reason: str) -> None:
        self.form = form
        self.reason = reason
        super().__init__(reason)


class FileAccessError(RedThreadError):
    def __init__(self, *, path: Path, access: FileAccess, reason: str) -> None:
        self.path = path
        self.access = access
        self.reason = reason
        super().__init__(f'{path} cannot be {access}: {reason}')


class SymlinkedPageError(RedThreadError):
    def __init__(self, *, page: Path, link: Path) -> None:
        self.page = page
        self.link = link
        super().__init__(
            f'{page} is not written: {link} is a symlink, so the text would replace a file '
            'somewhere else. Delete the link and run the command again.'
        )
