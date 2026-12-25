"""No skill or agent file escapes a plugin variable, because Claude Code keeps the backslash."""

from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path


class TestPluginVariables:
    escaped_variable = r'\${CLAUDE_'

    @pytest.fixture
    def prompt_files(self, repository_root: Path) -> tuple[Path, ...]:
        folders = map(repository_root.joinpath, ('agents', 'skills'))
        return tuple(sorted(file for folder in folders for file in folder.rglob('*.md')))

    def escapes_a_variable(self, file: Path) -> bool:
        return self.escaped_variable in file.read_text(encoding='utf-8')

    def test_no_prompt_file_escapes_a_plugin_variable(self, prompt_files: Sequence[Path]) -> None:
        assert prompt_files
        assert list(filter(self.escapes_a_variable, prompt_files)) == []
