"""An issue's body as Markdown: a ticket a session can build from with nothing else to read."""

from dataclasses import dataclass
from itertools import chain
from typing import TYPE_CHECKING

from red_thread_casefile.documents import FindingNodeBuilder, Note
from red_thread_casefile.views import NAMED_RANGE, list_caveats, list_named_finding_ids
from red_thread_casefile.writers.markdown import write_markdown_finding
from red_thread_core.documents import parse_line
from red_thread_core.dto import DTO
from red_thread_core.lines import trim
from red_thread_core.writers.markdown import write_markdown_line

from red_thread_plans.domain import FINDING_ID, HEADING, Lights
from red_thread_plans.policy.grounds import find_alias

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from red_thread_casefile.domain import CaseFinding
    from red_thread_casefile.views import Annotator
    from red_thread_core.codec import Codec

    from red_thread_plans.domain import PlanDocument, Risk, Section
    from red_thread_plans.issues.domain import IssueWording, TicketPlace

INTENT = 'Intent'
TICKET_SCHEMA = 'red-thread/ticket@1'
DEFAULT_BRANCH = 'the default branch'


class Block(DTO, frozen=True, kw_only=True, gc=False):
    title: str
    lines: tuple[str, ...]

    @property
    def text(self) -> str:
        body = '\n'.join(self.lines)
        return f'{HEADING}{self.title}\n\n{body}'


class TicketStamp(DTO, frozen=True, kw_only=True, gc=False, omit_defaults=True):
    schema: str
    plan: str
    revision: int
    head: str | None = None
    branch: str
    base: str | None = None
    lights: Lights | None = None
    epic: str | None = None
    worktree: str | None = None
    owns: tuple[str, ...] = ()


def write_code(text: str) -> str:
    return f'`{text}`'


def read_section(section: Section | None) -> tuple[str, ...]:
    if section is None:
        return ()
    return tuple(line.text for line in trim(section.lines))


def join_blocks(blocks: Iterable[Block]) -> str:
    return '\n\n'.join(block.text for block in blocks if block.lines)


def join_paragraphs(paragraphs: Iterable[str]) -> str:
    return '\n\n'.join(filter(None, paragraphs)) + '\n'


def write_stop(risk: Risk) -> str:
    return f'- {risk.signal} ({risk.name}: {risk.subject})'


def list_stack(place: TicketPlace) -> tuple[str, ...]:
    stacked = '' if place.below is None else f', on top of "{place.below}"'
    named = f'Worktree {write_code(place.worktree)}: ticket {write_code(place.slug)}'
    spot = parse_line(f'{place.position} of {place.size} in its stack{stacked}')
    owned = ', '.join(map(write_code, place.owns))
    return (
        f'- {named}, {write_markdown_line(spot)}.',
        f'- Change only {owned}. Another path belongs to another ticket: stop and ask.',
    )


def place_stamp(stamp: TicketStamp, place: TicketPlace | None) -> TicketStamp:
    if place is None:
        return stamp
    return stamp.replace_with(
        base=place.base, epic=place.epic, worktree=place.worktree, owns=place.owns
    )


def name_grounds_by_case(finding: CaseFinding, alias: str) -> CaseFinding:
    if finding.rests_on is None:
        return finding
    return finding.replace_with(rests_on=NAMED_RANGE.sub(rf'{alias}.\g<0>', finding.rests_on))


@dataclass(slots=True, kw_only=True, frozen=True)
class FindingScribe:
    findings: Mapping[str, CaseFinding]
    annotator: Annotator
    wording: IssueWording
    retired: frozenset[str] = frozenset()

    def list_origins(self, finding: CaseFinding) -> tuple[str, ...]:
        lead = self.annotator.get_lead(finding)
        return () if lead is None else (self.wording.recorded.format(head=lead),)

    def list_lost_grounds(self, finding: CaseFinding, finding_id: str) -> tuple[str, ...]:
        alias = find_alias(finding_id)
        named = list_named_finding_ids(finding.rests_on or '')
        lost = self.retired.intersection(f'{alias}.{ground}' for ground in named)
        return (self.wording.rests_on_retired,) if lost else ()

    def write_finding(self, finding: CaseFinding, finding_id: str) -> str:
        standing = self.wording.kinds[finding.kind]
        origins = (*self.list_origins(finding), *self.list_lost_grounds(finding, finding_id))
        aliased = name_grounds_by_case(finding, find_alias(finding_id))
        remarks = (standing, *origins, *list_caveats(aliased))
        notes = tuple(Note(kind='source', text=remark) for remark in remarks)
        node = FindingNodeBuilder(annotator=self.annotator).build(finding, notes)
        return write_markdown_finding(node.replace_with(finding_id=finding_id, lead=None))

    def write(self, finding_id: str) -> str:
        finding = self.findings.get(finding_id)
        if finding is None:
            return f'- {self.wording.retired} [{finding_id}]'
        return self.write_finding(finding, finding_id)

    def write_cited(self, texts: Iterable[str]) -> tuple[str, ...]:
        cited = chain.from_iterable(map(FINDING_ID.findall, texts))
        return tuple(map(self.write, dict.fromkeys(cited)))


@dataclass(slots=True, kw_only=True, frozen=True)
class TicketWriter:
    document: PlanDocument
    scribe: FindingScribe
    wording: IssueWording
    codec: Codec
    place: TicketPlace | None = None

    def list_place(self) -> tuple[str, ...]:
        branch = write_code(self.document.frontmatter.work_branch)
        base = DEFAULT_BRANCH if self.place is None else write_code(self.place.base)
        cut = (
            f'- Branch: {branch}, cut from {base}. When it exists already, go on from it.',
            '- Keep the name of the branch: the pull request is found by it.',
            f'- Pull request: one, from {branch} into {base}.',
        )
        return cut if self.place is None else (*cut, *list_stack(self.place))

    def list_parts(self) -> tuple[Block, ...]:
        return tuple(
            Block(title=part.title, lines=read_section(self.document.find_section(part.section)))
            for part in self.wording.parts
        )

    def list_stops(self) -> Block:
        stops = tuple(write_stop(risk) for risk in self.document.risks if risk.stops_work)
        return Block(title=self.wording.stops, lines=stops)

    def list_grounds(self, *shown: Block) -> Block:
        intent = read_section(self.document.find_section(INTENT))
        cited = (*chain.from_iterable(block.lines for block in shown), *intent)
        return Block(title=self.wording.grounds, lines=self.scribe.write_cited(cited))

    def write_stamp(self) -> str:
        frontmatter = self.document.frontmatter
        stamp = TicketStamp(
            schema=TICKET_SCHEMA,
            plan=frontmatter.id,
            revision=frontmatter.revision,
            head=frontmatter.head,
            branch=frontmatter.work_branch,
            lights=frontmatter.lights,
        )
        fields = self.codec.encode_text(place_stamp(stamp, self.place))
        summary = f'<details>\n<summary>{self.wording.summary}</summary>'
        return f'{summary}\n\n```yaml\n{fields}```\n\n</details>'

    def render(self) -> str:
        intent = '\n'.join(read_section(self.document.find_section(INTENT)))
        lights = self.document.frontmatter.lights
        guidance = '' if lights is None else self.wording.lights[lights]
        done, *rest = self.list_parts()
        stops = self.list_stops()
        place = Block(title=self.wording.place, lines=self.list_place())
        grounds = self.list_grounds(done, *rest, stops)
        return join_paragraphs((
            intent,
            self.wording.fill_provenance(self.document.frontmatter),
            guidance,
            join_blocks((done, place, *rest, stops, grounds)),
            self.write_stamp(),
        ))
