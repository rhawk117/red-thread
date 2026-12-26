"""The case file both ways: its Markdown files read into one case, and the scaffold init writes."""

from dataclasses import dataclass
from itertools import chain
from operator import attrgetter
from typing import TYPE_CHECKING

import msgspec
from red_thread_core.errors import MalformedDocumentError
from red_thread_core.frontmatter import FENCE, FenceReasons, FrontSplit, split_frontmatter
from red_thread_core.lines import number_lines, split_lines
from red_thread_core.timekeeping import write_moment

from red_thread_casefile.domain import CASE_FILE, THREAD_NAME, TITLE_MARK, Case, RoundStamp
from red_thread_casefile.errors import MalformedFrontmatterError, StrayThreadFileError
from red_thread_casefile.schemas.ledger import LedgerReader
from red_thread_casefile.schemas.lines import FIRST_LINE
from red_thread_casefile.schemas.readings import CaseReading, FileReading, Front

if TYPE_CHECKING:
    from collections.abc import Sequence

    from red_thread_core.codec import Codec

    from red_thread_casefile.domain import LedgerSource

FENCE_REASONS = FenceReasons(
    no_opening='it does not open with a --- line', no_closing='it has no closing --- line'
)


def write_title(target: str) -> str:
    return f'{TITLE_MARK}{" ".join(target.split())}'


@dataclass(slots=True, kw_only=True, frozen=True)
class CaseFileSchema:
    codec: Codec

    def decode_case(self, text: str) -> Case | MalformedFrontmatterError:
        decoded = self.codec.decode(text, dict[str, object])
        if isinstance(decoded, MalformedDocumentError):
            return MalformedFrontmatterError(file=CASE_FILE, reason=decoded.reason)

        try:
            case = Case.convert(decoded, strict=False)
        except msgspec.ValidationError as error:
            return MalformedFrontmatterError(file=CASE_FILE, reason=str(error))
        return case

    def read_front(self, source: LedgerSource) -> Front:
        lines = split_lines(source.text)
        every = number_lines(lines, FIRST_LINE)
        if source.name != CASE_FILE:
            return Front(body=every)

        split = split_frontmatter(lines)
        if not isinstance(split, FrontSplit):
            reason = FENCE_REASONS.explain(split)
            problem = MalformedFrontmatterError(file=CASE_FILE, reason=reason)
            kept = () if split == 'no_closing' else every
            return Front(body=kept, problems=(problem,))

        decoded = self.decode_case('\n'.join(('', *split.front)))
        body = every[split.closing + 1 :]
        if isinstance(decoded, MalformedFrontmatterError):
            return Front(body=body, problems=(decoded,))

        return Front(body=body, case=decoded)

    def read_source(self, source: LedgerSource) -> FileReading:
        if source.thread is not None and not THREAD_NAME.fullmatch(source.thread):
            return FileReading(problems=(StrayThreadFileError(file=source.name),))

        front = self.read_front(source)
        read = LedgerReader(source=source, codec=self.codec).read(front.body)
        return FileReading(located=read.located, problems=(*front.problems, *read.problems))

    def read(self, sources: Sequence[LedgerSource]) -> CaseReading:
        case = next((source for source in sources if source.name == CASE_FILE), None)
        front = None if case is None else self.read_front(case)
        readings = tuple(map(self.read_source, sources))
        return CaseReading(
            case=None if front is None else front.case,
            located=tuple(chain.from_iterable(map(attrgetter('located'), readings))),
            problems=tuple(chain.from_iterable(map(attrgetter('problems'), readings))),
        )

    def write(self, case: Case) -> str:
        written = {**msgspec.to_builtins(case), 'created': write_moment(case.created)}
        fields = self.codec.encode_text(written)
        opening = RoundStamp(number=0, day=case.created.date(), head=case.head)
        return f'{FENCE}\n{fields}{FENCE}\n\n{write_title(case.target)}\n\n{opening.heading}\n'
