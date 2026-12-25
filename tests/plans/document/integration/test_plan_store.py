"""FilePlanRepository over a real file: text that is not UTF-8 is refused with its path."""

from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_plans.domain import PLAN_FILE
from red_thread_plans.errors import UnreadableTextError
from red_thread_plans.store import FilePlanRepository

if TYPE_CHECKING:
    from pathlib import Path


def spoil(text: str, byte: int) -> bytes:
    return b''.join((text.encode('utf-8'), bytes((byte,)), b'\n'))


class TestFilePlanRepository:
    spoiled = st.builds(spoil, st.text(), st.integers(min_value=0x80, max_value=0xFF))

    def create_repository(
        self, tmp_path_factory: pytest.TempPathFactory, contents: bytes
    ) -> FilePlanRepository:
        path: Path = tmp_path_factory.mktemp('plan').joinpath(PLAN_FILE)
        path.write_bytes(contents)
        return FilePlanRepository(path=path)

    @pytest.mark.regression
    @given(contents=spoiled)
    @example(contents=b'caf\xe9\n')
    def test_a_file_that_is_not_utf8_is_refused_with_its_path(
        self, tmp_path_factory: pytest.TempPathFactory, contents: bytes
    ) -> None:
        repository = self.create_repository(tmp_path_factory, contents)

        with pytest.raises(UnreadableTextError) as refused:
            repository.read()

        assert refused.value.path == repository.path
