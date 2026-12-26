"""Which runs of a mark such as * or _ can pair up in a line, so that Markdown would hide them."""

import re
from itertools import chain, product
from typing import TYPE_CHECKING

from red_thread_core.dto import DTO
from red_thread_core.writers.autolinks import INERT

if TYPE_CHECKING:
    from collections.abc import Iterable

STAR, UNDERSCORE, TILDE = '*', '_', '~'
RULE_OF_THREE = 3


class Neighbours(DTO, frozen=True, kw_only=True, gc=False):
    before: str
    after: str

    @property
    def can_open(self) -> bool:
        is_free = self.after.isalnum() or not self.before.isalnum()
        return bool(self.after.strip()) and is_free

    @property
    def can_close(self) -> bool:
        is_free = self.before.isalnum() or not self.after.isalnum()
        return bool(self.before.strip()) and is_free


class Run(DTO, frozen=True, kw_only=True, gc=False):
    start: int
    end: int
    opens: bool
    closes: bool

    @property
    def length(self) -> int:
        return self.end - self.start

    def pairs_with(self, later: Run) -> bool:
        if self.end > later.start or not (self.opens and later.closes):
            return False

        if not (self.closes or later.opens) or self.length % RULE_OF_THREE == 0:
            return True

        return (self.length + later.length) % RULE_OF_THREE != 0


def read_neighbours(found: re.Match[str]) -> Neighbours:
    before = found.string[: found.start()].rstrip(TILDE)
    after = found.string[found.end() :].lstrip(TILDE)
    return Neighbours(before=before[-1:], after=after[:1])


def read_run(found: re.Match[str]) -> Run:
    beside = read_neighbours(found)
    is_underscore = found[0].startswith(UNDERSCORE)
    return Run(
        start=found.start(),
        end=found.end(),
        opens=beside.can_open and not (is_underscore and beside.before.isalnum()),
        closes=beside.can_close and not (is_underscore and beside.after.isalnum()),
    )


def list_paired(text: str, mark: str) -> Iterable[int]:
    runs = tuple(map(read_run, re.finditer(f'{re.escape(mark)}+', text)))
    pairs = (pair for pair in product(runs, runs) if pair[0].pairs_with(pair[1]))
    return chain.from_iterable(range(run.start, run.end) for run in chain.from_iterable(pairs))


def find_paired(text: str) -> frozenset[int]:
    struck = frozenset(list_paired(text, TILDE))
    settled = ''.join(INERT if index in struck else char for index, char in enumerate(text))
    return struck.union(list_paired(settled, STAR), list_paired(settled, UNDERSCORE))
