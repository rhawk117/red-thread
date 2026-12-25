"""Where one .red-thread/ directory and its pages sit."""

import os.path
from pathlib import Path

BOARD_PAGE = 'board.html'


def make_absolute(path: Path) -> Path:
    return Path(os.path.normpath(path.absolute()))
