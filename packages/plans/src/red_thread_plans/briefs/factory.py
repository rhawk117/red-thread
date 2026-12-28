"""The edge: opens a ticket's issue through gh, and its briefs under .red-thread/briefs/."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from red_thread_casefile.domain import STATE_DIRECTORY
from red_thread_core.places import find_placement, make_absolute
from red_thread_core.store import GitSourceTree

from red_thread_plans.briefs.domain import TICKET_FILE
from red_thread_plans.briefs.errors import MisplacedTicketError, MissingRootError
from red_thread_plans.briefs.schemas import TicketSchema
from red_thread_plans.briefs.services import BriefKeeper, TicketPuller
from red_thread_plans.briefs.store import DirectoryBriefLibrary
from red_thread_plans.domain import BRIEF_HOME
from red_thread_plans.factory import Plans
from red_thread_plans.issues.store import GhIssueTracker
from red_thread_plans.packaged import load_brief_outline, load_issue_wording

if TYPE_CHECKING:
    from pathlib import Path

    from red_thread_core.places import Placement

    from red_thread_plans.domain import Outline

PLACE = f'{STATE_DIRECTORY}/{BRIEF_HOME}/*/{TICKET_FILE}'


def locate_ticket(path: Path) -> Placement:
    found = find_placement(path, STATE_DIRECTORY)
    if found is None or not found.path.match(PLACE):
        raise MisplacedTicketError(path=make_absolute(path))
    return found


@dataclass(slots=True, kw_only=True, frozen=True)
class Briefs:
    plans: Plans = field(default_factory=Plans)
    outline: Outline = field(default_factory=load_brief_outline)

    @property
    def schema(self) -> TicketSchema:
        return TicketSchema(codec=self.plans.codec, wording=load_issue_wording())

    def open_puller(self, root: Path) -> TicketPuller:
        if not root.is_dir():
            raise MissingRootError(root=root)

        return TicketPuller(
            tracker=GhIssueTracker(root=root, program=self.plans.gh),
            library=DirectoryBriefLibrary(state=make_absolute(root).joinpath(STATE_DIRECTORY)),
            tree=GitSourceTree(root=root),
            clock=self.plans.clock,
            schema=self.schema,
        )

    def open_keeper(self, path: Path) -> BriefKeeper:
        placement = locate_ticket(path)
        library = DirectoryBriefLibrary(state=placement.state)
        return BriefKeeper(
            shelf=library.open(placement.path.parent.name),
            tree=GitSourceTree(root=placement.root),
            schema=self.schema,
            outline=self.outline,
            codec=self.plans.codec,
        )
