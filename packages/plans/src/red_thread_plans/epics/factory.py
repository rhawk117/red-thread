"""The edge: builds an epic's planner or publisher over epic.md, its tickets' plans and gh."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from red_thread_core.store import GitSourceTree

from red_thread_plans.domain import TICKET_HOME
from red_thread_plans.epics.publishing import EpicPublisher
from red_thread_plans.epics.services import EpicPlanner
from red_thread_plans.epics.store import DirectoryTicketShelf
from red_thread_plans.factory import Plans, locate
from red_thread_plans.packaged import load_epic_outline
from red_thread_plans.store import DirectoryCaseShelf, FilePlanRepository

if TYPE_CHECKING:
    from pathlib import Path

    from red_thread_plans.domain import Outline


@dataclass(slots=True, kw_only=True, frozen=True)
class Epics:
    plans: Plans = field(default_factory=Plans)
    outline: Outline = field(default_factory=load_epic_outline)

    def open_planner(self, path: Path) -> EpicPlanner:
        placement = locate(path)
        home = placement.state.joinpath(TICKET_HOME)
        return EpicPlanner(
            shelf=DirectoryCaseShelf(state=placement.state, codec=self.plans.codec),
            tickets=DirectoryTicketShelf(home=home, plans=self.plans),
            epic=FilePlanRepository(path=placement.file),
            tree=GitSourceTree(root=placement.root),
            clock=self.plans.clock,
            outline=self.outline,
            codec=self.plans.codec,
        )

    def open_publisher(self, path: Path) -> EpicPublisher:
        return EpicPublisher(planner=self.open_planner(path), desk=self.plans.open_desk(path))
