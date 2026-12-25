"""The files the findings cite, each read once and each line scrubbed when it is first looked at."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

    from red_thread_core.redaction import SecretPatterns
    from red_thread_core.store import SourceTree


@dataclass(slots=True, kw_only=True, frozen=True)
class ScrubbedLines:
    lines: tuple[str, ...]
    patterns: SecretPatterns
    scrubbed: dict[int, str] = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.lines)

    def __getitem__(self, index: int, /) -> str:
        if index not in self.scrubbed:
            self.scrubbed[index] = self.patterns.scrub_text(self.lines[index])
        return self.scrubbed[index]

    def __iter__(self) -> Iterator[str]:
        return map(self.__getitem__, range(len(self)))


@dataclass(slots=True, kw_only=True, frozen=True)
class CitedFiles:
    tree: SourceTree
    patterns: SecretPatterns
    opened: dict[str, ScrubbedLines | None] = field(default_factory=dict)

    def open(self, path: str) -> ScrubbedLines | None:
        lines = self.tree.read_lines(path)
        if lines is None:
            return None
        return ScrubbedLines(lines=lines, patterns=self.patterns)

    def is_outside(self, path: str) -> bool:
        return self.tree.is_outside(path)

    def read(self, path: str) -> ScrubbedLines | None:
        if path not in self.opened:
            self.opened[path] = self.open(path)
        return self.opened[path]
