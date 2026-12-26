"""The use cases of a case file: frame it, read it, check it and show it."""

from dataclasses import dataclass, field
from itertools import chain
from typing import TYPE_CHECKING

from red_thread_core.dto import DTO
from red_thread_core.redaction import create_secret_patterns

from red_thread_casefile.domain import (
    STATE_DIRECTORY,
    Capabilities,
    Case,
    CaseKind,
    Citation,
    is_current,
)
from red_thread_casefile.errors import MalformedCaseError
from red_thread_casefile.policy import (
    CitationCheck,
    CitationPolicy,
    CitationReader,
    FindingPolicy,
    SupersedePolicy,
    get_page_problem,
)
from red_thread_casefile.schemas import CaseFileSchema, load_record
from red_thread_casefile.services.cited import CitedFiles
from red_thread_casefile.services.scrubbing import Scrubber
from red_thread_casefile.util import rank_languages
from red_thread_casefile.views import Board, BoardOptions

if TYPE_CHECKING:
    from red_thread_core.codec import Codec
    from red_thread_core.redaction import SecretPatterns
    from red_thread_core.store import SourceTree
    from red_thread_core.timekeeping import Clock

    from red_thread_casefile.documents import Wording
    from red_thread_casefile.domain import CaseFinding, CaseLedger, CaseRecord, LocatedFinding
    from red_thread_casefile.errors import CaseFileError
    from red_thread_casefile.schemas import CaseReading
    from red_thread_casefile.store import CaseRepository

type Problems = tuple[CaseFileError, ...]

EXCLUDED = f'{STATE_DIRECTORY}/'


class Framing(DTO, frozen=True, kw_only=True, gc=False):
    id: str
    target: str
    kind: CaseKind
    bar: str
    publish: bool = False


class Checked(DTO, frozen=True, kw_only=True, gc=False):
    problems: Problems
    citation_checks: tuple[CitationCheck, ...]


@dataclass(slots=True, kw_only=True, frozen=True)
class Inspector:
    files: CitedFiles
    scrubber: Scrubber
    ledger: CaseLedger
    head: str | None

    def probe(self, finding: CaseFinding) -> CitationReader | None:
        citation = Citation(raw=finding.citation or '')
        if citation.path is None or citation.line is None:
            return None
        lines = self.files.read(citation.path)
        return CitationReader(
            quote=finding.quote or '',
            line=citation.line,
            lines=lines,
            written=() if lines is None else lines.lines,
            is_outside=self.files.is_outside(citation.path),
        )

    def inspect(self, finding: CaseFinding) -> CitationCheck:
        probe = self.probe(finding)
        if probe is None or finding.quote is None:
            return CitationCheck(
                finding_id=finding.finding_id, citation=finding.citation or '', state='unchecked'
            )
        return CitationCheck(
            finding_id=finding.finding_id,
            citation=finding.citation or '',
            state=probe.get_state(),
            moved_to=probe.moved_to,
        )

    def find_citations(self) -> tuple[CitationCheck, ...]:
        cited = (finding for finding in self.ledger.live if finding.citation is not None)
        return tuple(map(self.inspect, cited))

    def get_citation_problem(self, located: LocatedFinding) -> CaseFileError | None:
        probe = self.probe(located.finding)
        if probe is None:
            return None
        policy = CitationPolicy(
            finding=located.finding,
            location=located.location,
            probe=probe,
            is_fresh=is_current(located.finding.head, self.head),
        )
        return policy.get_citation_problem()

    def find_problems(self, located: LocatedFinding) -> Problems:
        supersede = SupersedePolicy(
            finding=located.finding,
            location=located.location,
            known_finding_ids=self.ledger.finding_ids,
        ).get_supersede_problem()
        always = (*filter(None, (supersede,)), *self.scrubber.find_finding_problems(located))
        if located.finding.finding_id in self.ledger.retired:
            return always

        rules = FindingPolicy(
            finding=located.finding, location=located.location
        ).get_finding_issues()
        citation = self.get_citation_problem(located)
        return (*rules, *filter(None, (citation,)), *always)


@dataclass(slots=True, kw_only=True, frozen=True)
class CaseFile:
    repository: CaseRepository
    tree: SourceTree
    clock: Clock
    wording: Wording
    codec: Codec
    patterns: SecretPatterns = field(default_factory=create_secret_patterns)

    @property
    def schema(self) -> CaseFileSchema:
        return CaseFileSchema(codec=self.codec)

    def frame(self, framing: Framing) -> Case:
        capabilities = Capabilities(languages=rank_languages(self.tree.list_files()))
        case = Case(
            id=framing.id,
            target=framing.target,
            kind=framing.kind,
            bar=framing.bar,
            publish=framing.publish,
            created=self.clock.now(),
            head=self.tree.get_head(),
            capabilities=capabilities,
        )
        self.repository.create(self.schema.write(case))
        self.tree.exclude(EXCLUDED)
        return case

    def read(self) -> CaseReading:
        return self.schema.read(self.repository.read())

    def load(self) -> CaseRecord:
        record = load_record(self.read())
        if isinstance(record, MalformedCaseError):
            raise record
        return record

    @property
    def scrubber(self) -> Scrubber:
        return Scrubber(patterns=self.patterns)

    def create_inspector(self, ledger: CaseLedger) -> Inspector:
        return Inspector(
            files=CitedFiles(tree=self.tree, patterns=self.patterns),
            scrubber=self.scrubber,
            ledger=ledger,
            head=self.tree.get_head(),
        )

    def find_citations(self, ledger: CaseLedger) -> tuple[CitationCheck, ...]:
        return self.create_inspector(ledger).find_citations()

    def find_case_problems(self, case: Case | None) -> Problems:
        if case is None:
            return ()
        page = None if case.page_url is None else get_page_problem(case.page_url)
        return (*filter(None, (page,)), *self.scrubber.find_case_problems(case))

    def check(self) -> Checked:
        reading = self.read()
        inspector = self.create_inspector(reading.ledger)
        found = chain.from_iterable(map(inspector.find_problems, reading.located))
        return Checked(
            problems=(*reading.problems, *self.find_case_problems(reading.case), *found),
            citation_checks=inspector.find_citations(),
        )

    def show(self, options: BoardOptions | None = None) -> str:
        record = self.load()
        board = Board(
            case=record.case,
            ledger=record.ledger,
            headings=self.wording.headings,
            head=self.tree.get_head(),
            options=options or BoardOptions(),
            citation_checks=self.find_citations(record.ledger),
        )
        return board.render()
