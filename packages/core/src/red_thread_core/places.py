"""Where one .red-thread/ directory, its pages and the repository it belongs to sit."""

import os.path
from pathlib import Path

from red_thread_core.dto import DTO

BOARD_PAGE = 'board.html'


class Placement(DTO, frozen=True, kw_only=True, gc=False):
    path: Path
    state: Path

    @property
    def root(self) -> Path:
        return self.state.parent


def make_absolute(path: Path) -> Path:
    return Path(os.path.normpath(path.absolute()))


def find_state(path: Path, state_name: str) -> Path | None:
    return next((place for place in (path, *path.parents) if place.name == state_name), None)


def find_placement(path: Path, state_name: str) -> Placement | None:
    spellings = (make_absolute(path), path.resolve())
    found = ((spelling, find_state(spelling, state_name)) for spelling in spellings)
    return next(
        (Placement(path=spelling, state=state) for spelling, state in found if state is not None),
        None,
    )
