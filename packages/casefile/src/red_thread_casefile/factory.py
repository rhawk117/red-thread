"""The edge: builds a case file over a real directory, its git tree and the system clock."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from red_thread_core.codec import create_json_codec, create_yaml_codec
from red_thread_core.places import find_placement, make_absolute
from red_thread_core.redaction import create_secret_patterns
from red_thread_core.store import DirectoryPageStore, GitSourceTree
from red_thread_core.timekeeping import SystemClock

from red_thread_casefile.domain import STATE_DIRECTORY, build_case_id
from red_thread_casefile.errors import MisplacedCaseError
from red_thread_casefile.packaged import load_lens_book, load_wording
from red_thread_casefile.services import CaseFile, Press
from red_thread_casefile.store import DirectoryCaseRepository

if TYPE_CHECKING:
    from pathlib import Path

    from red_thread_core.codec import Codec
    from red_thread_core.places import Placement
    from red_thread_core.redaction import SecretPatterns
    from red_thread_core.timekeeping import Clock

    from red_thread_casefile.documents import Wording
    from red_thread_casefile.lenses import LensBook


def locate(directory: Path) -> Placement:
    placement = find_placement(directory, STATE_DIRECTORY)
    if placement is None:
        raise MisplacedCaseError(path=make_absolute(directory))

    return placement


@dataclass(slots=True, kw_only=True, frozen=True)
class CaseFiles:
    clock: Clock = field(default_factory=SystemClock)
    wording: Wording = field(default_factory=load_wording)
    book: LensBook = field(default_factory=load_lens_book)
    yaml: Codec = field(default_factory=create_yaml_codec)
    json: Codec = field(default_factory=create_json_codec)
    patterns: SecretPatterns = field(default_factory=create_secret_patterns)

    def name_case(self, label: str) -> str:
        return build_case_id(self.clock.now(), self.patterns.scrub_text(label))

    def bind(self, directory: Path) -> CaseFile:
        placement = locate(directory)
        return CaseFile(
            repository=DirectoryCaseRepository(directory=placement.path),
            tree=GitSourceTree(root=placement.root),
            clock=self.clock,
            wording=self.wording,
            codec=self.yaml,
            patterns=self.patterns,
        )

    def open_press(self, directory: Path) -> Press:
        return Press(
            record=self.bind(directory),
            pages=DirectoryPageStore(directory=locate(directory).path),
            book=self.book,
        )
