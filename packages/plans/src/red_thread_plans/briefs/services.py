"""Reads a ticket back from its issue, starts its briefs, and checks them against it."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from red_thread_casefile.domain import shorten_head
from red_thread_casefile.services.casefile import EXCLUDED

from red_thread_plans.briefs.domain import (
    ISSUE_NUMBER,
    TASK_NAME,
    Brief,
    BriefFrontmatter,
    BriefSet,
    Pulled,
    Ticket,
    TicketFrontmatter,
    count_task,
    name_task,
)
from red_thread_plans.briefs.errors import (
    BriefFaultError,
    BriefNameError,
    BriefsRejectedError,
    ClosedTicketError,
    NoBriefsError,
    NotTicketError,
    TicketCopyError,
    UnknownIssueError,
    UnpulledTicketError,
)
from red_thread_plans.briefs.policy import BriefPolicy, CutPolicy
from red_thread_plans.briefs.schemas import TicketBodyFault, read_brief, write_brief
from red_thread_plans.errors import PlanError
from red_thread_plans.fields import ISSUE_URL, get_title_problem
from red_thread_plans.globs import list_directories
from red_thread_plans.issues.signature import is_as_written

if TYPE_CHECKING:
    from pathlib import Path

    from red_thread_core.codec import Codec
    from red_thread_core.store import SourceTree
    from red_thread_core.timekeeping import Clock

    from red_thread_plans.briefs.schemas import TicketSchema
    from red_thread_plans.briefs.store import BriefLibrary, BriefShelf
    from red_thread_plans.domain import Outline
    from red_thread_plans.issues.store import IssueTracker
    from red_thread_plans.policy import Problems


def read_issue_name(issue: str) -> str | UnknownIssueError:
    numbered = ISSUE_NUMBER.fullmatch(issue)
    if numbered is not None:
        return str(numbered['number'])
    return issue if ISSUE_URL.fullmatch(issue) else UnknownIssueError(issue=issue)


@dataclass(slots=True, kw_only=True, frozen=True)
class TicketPuller:
    tracker: IssueTracker
    library: BriefLibrary
    tree: SourceTree
    clock: Clock
    schema: TicketSchema

    def find_before(self, shelf: BriefShelf) -> Ticket | None:
        held = shelf.find_ticket()
        ticket = None if held is None else self.schema.read(held)
        return ticket if isinstance(ticket, Ticket) else None

    def pull(self, issue: str) -> Pulled:
        name = read_issue_name(issue)
        if isinstance(name, UnknownIssueError):
            raise name

        tracked = self.tracker.find_issue(name)
        ticket = self.schema.create_ticket(tracked.url, tracked.title, tracked.body)
        if isinstance(ticket, TicketBodyFault):
            raise NotTicketError(issue=tracked.url, reason=ticket.reason)

        if tracked.is_closed:
            raise ClosedTicketError(issue=tracked.url)

        shelf = self.library.open(ticket.stamp.plan)
        before = self.find_before(shelf)
        fields = TicketFrontmatter(
            issue=ticket.issue, title=ticket.title, read=self.clock.now().date()
        )
        self.tree.exclude(EXCLUDED)
        return Pulled(
            path=shelf.write_ticket(self.schema.write(fields, ticket)),
            ticket=ticket,
            before=before,
            is_as_written=is_as_written(tracked.body),
            waits_for=tuple(sorted(tracked.blocked_by.urls)),
            names=shelf.list_names(),
        )


@dataclass(slots=True, kw_only=True, frozen=True)
class BriefKeeper:
    shelf: BriefShelf
    tree: SourceTree
    schema: TicketSchema
    outline: Outline
    codec: Codec

    def read_ticket(self) -> Ticket:
        path = self.shelf.ticket_path
        text = self.shelf.find_ticket()
        if text is None:
            raise UnpulledTicketError(path=path)

        ticket = self.schema.read(text)
        if isinstance(ticket, TicketBodyFault):
            raise TicketCopyError(path=path, reason=ticket.reason)

        return ticket

    def add(self, title: str) -> Path:
        ticket = self.read_ticket()
        if problem := get_title_problem(title):
            raise problem

        name = name_task(max(map(count_task, self.shelf.list_names()), default=0) + 1)
        head = self.tree.get_head()
        fields = BriefFrontmatter(
            ticket=ticket.number,
            revision=ticket.stamp.revision,
            task=name,
            title=title,
            head=None if head is None else shorten_head(head),
        )
        return self.shelf.create(name, write_brief(self.codec, fields, self.outline))

    def try_brief(self, name: str) -> Brief | PlanError:
        try:
            return read_brief(self.codec, name, self.shelf.read(name))
        except PlanError as error:
            return error

    def list_brief_issues(
        self, cut: BriefSet, tasks: frozenset[str], directories: frozenset[str]
    ) -> Problems:
        policies = (
            BriefPolicy(
                brief=brief,
                ticket=cut.ticket,
                outline=self.outline,
                names=tasks,
                directories=directories,
            )
            for brief in cut.briefs
        )
        return tuple(
            BriefFaultError(name=policy.brief.name, problem=problem)
            for policy in policies
            for problem in policy.get_brief_issues()
        )

    def load(self) -> BriefSet:
        ticket = self.read_ticket()
        names = self.shelf.list_names()
        if not names:
            raise NoBriefsError

        tried = {name: self.try_brief(name) for name in names if TASK_NAME.fullmatch(name)}
        faults = {name: brief for name, brief in tried.items() if isinstance(brief, PlanError)}
        briefs = tuple(brief for brief in tried.values() if isinstance(brief, Brief))
        cut = BriefSet(ticket=ticket, briefs=briefs)
        directories = list_directories(self.tree.list_files())
        policy = CutPolicy(cut=cut, directories=directories, is_complete=len(briefs) == len(names))
        problems = (
            *(BriefNameError(name=name) for name in names if name not in tried),
            *(BriefFaultError(name=name, problem=fault) for name, fault in faults.items()),
            *self.list_brief_issues(cut, frozenset(tried), directories),
            *policy.get_cut_issues(),
        )
        if problems:
            raise BriefsRejectedError(problems=problems)

        return cut
