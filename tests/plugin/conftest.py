"""A PATH on which a hook's program is missing, or cannot start."""

import shutil
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def programs(tmp_path: Path) -> Path:
    shell = shutil.which('sh')
    if shell is None:
        pytest.skip('the hook needs sh')
    directory = tmp_path.joinpath('bin')
    directory.mkdir()
    directory.joinpath('sh').symlink_to(shell)
    return directory


@pytest.fixture
def failing_uv(programs: Path) -> Path:
    script = programs.joinpath('uv')
    script.write_text('#!/bin/sh\necho "No interpreter found" >&2\nexit 2\n', encoding='utf-8')
    script.chmod(0o755)
    return programs
