"""FilePlanRepository over a real file: a file it cannot use is refused with its path."""

from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_core.errors import FileAccessError
from red_thread_plans.domain import PLAN_FILE
from red_thread_plans.errors import UnreadableTextError
from red_thread_plans.store import FilePlanRepository

if TYPE_CHECKING:
    from pathlib import Path


def spoil(text: str, byte: int) -> bytes:
    return b''.join((text.encode('utf-8'), bytes((byte,)), b'\n'))


class TestFilePlanRepository:
    @pytest.fixture
    def marked(self, tmp_path: Path) -> FilePlanRepository:
        path = tmp_path.joinpath(PLAN_FILE)
        path.write_text('---\n', encoding='utf-8-sig')
        return FilePlanRepository(path=path)

    @pytest.fixture
    def below_a_file(self, tmp_path: Path) -> FilePlanRepository:
        tmp_path.joinpath('tickets').write_text('', encoding='utf-8')
        return FilePlanRepository(path=tmp_path.joinpath('tickets', PLAN_FILE))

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

    def test_a_byte_order_mark_is_not_part_of_the_plan(self, marked: FilePlanRepository) -> None:
        assert marked.read() == '---\n'

    def test_a_plan_below_a_file_is_refused_with_its_path(
        self, below_a_file: FilePlanRepository
    ) -> None:
        with pytest.raises(FileAccessError) as refused:
            below_a_file.create('---\n')

        assert refused.value.path == below_a_file.path
