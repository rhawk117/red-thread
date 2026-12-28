"""A ticket's issue and its briefs as text: what is read out of a body, and what is written."""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from red_thread_core.dto import DTO
from red_thread_core.errors import MalformedDocumentError
from red_thread_core.frontmatter import FENCE, FrontSplit, split_frontmatter
from red_thread_core.lines import cut_at, find_fenced, number_lines, split_lines

from red_thread_plans.briefs.domain import Brief, BriefFrontmatter, Ticket, TicketFrontmatter
from red_thread_plans.briefs.errors import BriefShapeError
from red_thread_plans.domain import ACCEPTANCE, HEADING, ITEM, find_section, read_criteria
from red_thread_plans.errors import PlanShapeError
from red_thread_plans.fields import ISSUE_URL, RECORD_ID
from red_thread_plans.hints import FieldHint, explain_fault, suggest_fix
from red_thread_plans.issues.schemas import TICKET_SCHEMA, TicketStamp
from red_thread_plans.schemas import (
    FENCE_REASONS,
    create_section,
    fold_lines,
    split_document,
    write_scaffold,
)

if TYPE_CHECKING:
    from red_thread_core.codec import Codec

    from red_thread_plans.domain import Criterion, Outline
    from red_thread_plans.issues.domain import IssueWording

NO_STAMP = 'its text has no block for programs at the end, which publish writes'
NO_CRITERION = 'it lists no criterion under "{title}"'
WRONG_SCHEMA = 'its block names the schema {schema}, and this red-thread reads ' + TICKET_SCHEMA
WRONG_PLAN = 'its block names the plan {plan!r}, which is not the id of a plan'
WRONG_LINK = '{issue} is not the link of an issue'
BRIEF_HINTS = (
    FieldHint(key='schema', fix='Keep the line that add wrote'),
    FieldHint(key='ticket', fix='Write the number of the issue, such as ticket: 42'),
    FieldHint(key='revision', fix="Write the ticket's revision, such as revision: 2"),
    FieldHint(key='task', fix='Write the name of this file, such as task: T3'),
    FieldHint(key='title', fix='Write the title in quotes'),
    FieldHint(key='head', fix='Write the commit in quotes, such as head: "1234567", or null'),
    FieldHint(key='depends_on', fix='Write the names of other briefs, such as depends_on: [T1]'),
    FieldHint(key='owns', fix='Write each path in quotes, such as owns: ["src/queue.py"]'),
    FieldHint(key='meets', fix="Write the numbers of the ticket's criteria, such as meets: [1, 3]"),
    FieldHint(key='acceptance', fix='Write each as an item of its own, in quotes'),
    FieldHint(key='verify', fix='Write one command in quotes'),
    FieldHint(key='agent', fix='Write the name of one agent in quotes, or null'),
    FieldHint(key='skills', fix='Write a list of names, such as skills: ["plugin:skill"], or []'),
    FieldHint(key='mcp_tools', fix='Write a list of whole tool names, or []'),
)


class TicketText(DTO, frozen=True, kw_only=True, gc=False):
    stamp: TicketStamp
    criteria: tuple[str, ...]


class TicketBodyFault(DTO, frozen=True, kw_only=True, gc=False):
    reason: str


def write_criterion(criterion: Criterion) -> str:
    return fold_lines(criterion.lines).removeprefix(ITEM)


def get_stamp_fault(stamp: TicketStamp) -> TicketBodyFault | None:
    if stamp.schema != TICKET_SCHEMA:
        return TicketBodyFault(reason=WRONG_SCHEMA.format(schema=stamp.schema))

    if not RECORD_ID.fullmatch(stamp.plan):
        return TicketBodyFault(reason=WRONG_PLAN.format(plan=stamp.plan))

    return None


@dataclass(slots=True, kw_only=True, frozen=True)
class TicketSchema:
    codec: Codec
    wording: IssueWording

    @property
    def fold(self) -> re.Pattern[str]:
        summary = re.escape(self.wording.summary)
        opening = rf'^<details>\n<summary>{summary}</summary>\n+'
        return re.compile(rf'{opening}```yaml\n(?P<fields>.*?)^```$', re.DOTALL | re.MULTILINE)

    @property
    def criteria_title(self) -> str:
        parts = (part.title for part in self.wording.parts if part.section == ACCEPTANCE)
        return next(parts, ACCEPTANCE)

    def read_stamp(self, body: str) -> TicketStamp | TicketBodyFault:
        folds = tuple(self.fold.finditer(body))
        if not folds:
            return TicketBodyFault(reason=NO_STAMP)

        stamp = self.codec.decode(str(folds[-1]['fields']), TicketStamp)
        if isinstance(stamp, MalformedDocumentError):
            return TicketBodyFault(reason=f'its block for programs cannot be read: {stamp.reason}')

        return get_stamp_fault(stamp) or stamp

    def read_criteria(self, body: str) -> tuple[str, ...]:
        lines = number_lines(split_lines(body), 1)
        cuts = cut_at(lines, HEADING, find_fenced(lines))
        section = find_section(map(create_section, cuts.parts), self.criteria_title)
        return () if section is None else tuple(map(write_criterion, read_criteria(section.lines)))

    def read_body(self, body: str) -> TicketText | TicketBodyFault:
        stamp = self.read_stamp('\n'.join(split_lines(body)))
        if isinstance(stamp, TicketBodyFault):
            return stamp

        criteria = self.read_criteria(body)
        if not criteria:
            return TicketBodyFault(reason=NO_CRITERION.format(title=self.criteria_title))

        return TicketText(stamp=stamp, criteria=criteria)

    def create_ticket(self, issue: str, title: str, body: str) -> Ticket | TicketBodyFault:
        if not ISSUE_URL.fullmatch(issue):
            return TicketBodyFault(reason=WRONG_LINK.format(issue=issue))

        text = self.read_body(body)
        if isinstance(text, TicketBodyFault):
            return text

        settled = '\n'.join(split_lines(body)).strip()
        return Ticket(
            issue=issue, title=title, body=settled, stamp=text.stamp, criteria=text.criteria
        )

    def read(self, text: str) -> Ticket | TicketBodyFault:
        lines = split_lines(text)
        split = split_frontmatter(lines)
        if not isinstance(split, FrontSplit):
            return TicketBodyFault(reason=FENCE_REASONS.explain(split))

        fields = self.codec.decode('\n'.join(split.front), TicketFrontmatter)
        if isinstance(fields, MalformedDocumentError):
            return TicketBodyFault(reason=fields.reason)

        body = '\n'.join(lines[split.closing + 1 :])
        return self.create_ticket(fields.issue, fields.title, body)

    def write(self, fields: TicketFrontmatter, ticket: Ticket) -> str:
        front = self.codec.encode_text(fields)
        return f'{FENCE}\n{front}{FENCE}\n\n{ticket.body}\n'


def read_brief(codec: Codec, name: str, text: str) -> Brief | BriefShapeError:
    halves = split_document(text)
    if isinstance(halves, PlanShapeError):
        return BriefShapeError(reason=halves.reason, hint=halves.hint)

    fields = codec.decode(halves.front, BriefFrontmatter)
    if isinstance(fields, MalformedDocumentError):
        fault = explain_fault(codec, halves.front, fields.reason)
        return BriefShapeError(reason=fault.reason, hint=suggest_fix(BRIEF_HINTS, fault.key))

    return Brief(name=name, frontmatter=fields, sections=halves.sections, stray=halves.stray)


def write_brief(codec: Codec, fields: BriefFrontmatter, outline: Outline) -> str:
    return write_scaffold(codec.encode_text(fields), fields.title, outline)
