"""Code fences in numbered lines: which lines open, close and keep one, and what a fence holds."""

from dataclasses import dataclass

import pytest
from hypothesis import given
from hypothesis import strategies as st
from red_thread_core.lines import (
    find_enclosed,
    find_fenced,
    find_open_fence,
    follow_fence,
    number_lines,
)

from tests.params import as_params

BACKTICKS = '```'
TILDES = '~~~'


@dataclass(slots=True, kw_only=True, frozen=True)
class FenceStep:
    name: str
    text: str
    opened: str = ''
    after: str = ''
    marks: tuple[pytest.MarkDecorator, ...] = ()


def fence_opening_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'step',
        as_params((
            FenceStep(name='backticks', text=BACKTICKS, after=BACKTICKS),
            FenceStep(name='tildes', text=TILDES, after=TILDES),
            FenceStep(name='with-a-language', text=f'{BACKTICKS}sh', after=BACKTICKS),
            FenceStep(name='indented', text=f'  {BACKTICKS}', after=BACKTICKS),
            FenceStep(name='tildes-then-code', text=f'{TILDES} `a`', after=TILDES),
            FenceStep(name='item-of-a-list', text=f'- {BACKTICKS}sh', after=BACKTICKS),
            FenceStep(name='item-of-a-numbered-list', text=f'  1. {TILDES}', after=TILDES),
            FenceStep(name='item-of-an-inner-list', text=f'- 2) {BACKTICKS}', after=BACKTICKS),
            FenceStep(name='two-backticks', text='``'),
            FenceStep(name='code-span-in-an-item', text=f'- {BACKTICKS}sh{BACKTICKS} runs it'),
            FenceStep(name='code-span', text=f'{BACKTICKS}sh{BACKTICKS} runs it'),
            FenceStep(name='below-text', text=f'run {BACKTICKS}'),
        )),
    )


def fence_closing_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'step',
        as_params((
            FenceStep(name='trailing-blanks', opened=BACKTICKS, text=f'{BACKTICKS}  '),
            FenceStep(name='indented', opened=TILDES, text=f'  {TILDES}'),
            FenceStep(
                name='with-a-language', opened=BACKTICKS, text=f'{BACKTICKS}sh', after=BACKTICKS
            ),
            FenceStep(
                name='item-of-a-list', opened=BACKTICKS, text=f'- {BACKTICKS}', after=BACKTICKS
            ),
            FenceStep(name='tildes', opened=BACKTICKS, text=TILDES, after=BACKTICKS),
            FenceStep(name='backticks', opened=TILDES, text=BACKTICKS, after=TILDES),
            FenceStep(name='heading', opened=TILDES, text='## usage', after=TILDES),
            FenceStep(name='blank', opened=TILDES, text='', after=TILDES),
        )),
    )


class TestFollowFence:
    marks = st.sampled_from(('`', '~'))
    sizes = st.integers(min_value=3, max_value=8)

    @fence_opening_cases()
    def test_only_a_line_that_starts_with_a_fence_opens_one(self, step: FenceStep) -> None:
        assert follow_fence(step.opened, step.text) == step.after

    @fence_closing_cases()
    def test_only_the_same_fence_and_nothing_else_closes_one(self, step: FenceStep) -> None:
        assert follow_fence(step.opened, step.text) == step.after

    @given(mark=marks, opened=sizes, closing=sizes)
    def test_a_fence_as_long_or_longer_closes_and_a_shorter_one_does_not(
        self, mark: str, opened: int, closing: int
    ) -> None:
        after = follow_fence(mark * opened, mark * closing)

        assert after == ('' if closing >= opened else mark * opened)


class TestFencedLines:
    fences = st.sampled_from((BACKTICKS, TILDES, '````'))
    texts = st.lists(st.text(st.characters(codec='utf-8', exclude_characters='\n`~')), max_size=4)

    @given(texts=texts)
    def test_text_with_no_fence_holds_no_fenced_line(self, texts: list[str]) -> None:
        lines = number_lines(texts, 1)

        assert find_fenced(lines) == frozenset()
        assert find_enclosed(lines) == frozenset()
        assert find_open_fence(lines) is None

    @given(fence=fences, above=texts, held=texts, below=texts)
    def test_a_closed_block_is_fenced_from_its_opening_to_its_closing(
        self, fence: str, above: list[str], held: list[str], below: list[str]
    ) -> None:
        lines = number_lines((*above, fence, *held, fence, *below), 1)
        opening = len(above) + 1

        assert find_fenced(lines) == frozenset(range(opening, opening + len(held) + 2))
        assert find_fenced(lines) - find_enclosed(lines) == {opening}
        assert find_open_fence(lines) is None

    def test_a_block_in_a_list_item_ends_at_its_closing_fence(self) -> None:
        lines = number_lines(('- ```sh', '  make test', '  ```', '- run it'), 1)

        assert find_fenced(lines) == frozenset({1, 2, 3})
        assert find_enclosed(lines) == frozenset({2, 3})
        assert find_open_fence(lines) is None

    @given(fence=fences, above=texts, held=texts)
    def test_an_open_block_is_fenced_to_the_end_and_found_by_its_opening(
        self, fence: str, above: list[str], held: list[str]
    ) -> None:
        lines = number_lines((TILDES, TILDES, *above, f'{fence}sh', *held), 1)
        opening = len(above) + 3

        assert find_fenced(lines) == frozenset({1, 2, *range(opening, len(lines) + 1)})
        assert find_open_fence(lines) == lines[opening - 1]
