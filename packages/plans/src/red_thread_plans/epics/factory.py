"""The edge: builds an epic's planner, publisher or monitor over its files, git and gh."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from red_thread_core.store import DirectoryPageStore, ErrorStreamNotices, GitSourceTree
from red_thread_core.timekeeping import SystemPause

from red_thread_plans.domain import TICKET_HOME
from red_thread_plans.epics.publishing import EpicPublisher
from red_thread_plans.epics.services import EpicPlanner
from red_thread_plans.epics.store import DirectoryTicketShelf
from red_thread_plans.factory import Plans, locate
from red_thread_plans.issues.store import GhIssueTracker
from red_thread_plans.packaged import load_epic_outline
from red_thread_plans.progress.services import EpicMonitor, ProgressReader
from red_thread_plans.progress.store import (
    PULL_FIELDS,
    FileSnapshotStore,
    GhWorkTracker,
    GitCommitLog,
    WorktreeBriefs,
)
from red_thread_plans.store import DirectoryCaseShelf, FilePlanRepository

if TYPE_CHECKING:
    from pathlib import Path

    from red_thread_core.store import Notices
    from red_thread_core.timekeeping import Pause

    from red_thread_plans.domain import Outline


@dataclass(slots=True, kw_only=True, frozen=True)
class Epics:
    plans: Plans = field(default_factory=Plans)
    outline: Outline = field(default_factory=load_epic_outline)
    pause: Pause = field(default_factory=SystemPause)
    notices: Notices = field(default_factory=ErrorStreamNotices)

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

    def open_reader(self, path: Path) -> ProgressReader:
        root = locate(path).root
        plans, git = self.plans, GitSourceTree(root=root)
        issues = GhIssueTracker(root=root, program=plans.gh, pull_fields=PULL_FIELDS)
        return ProgressReader(
            planner=self.open_planner(path),
            tracker=GhWorkTracker(issues=issues),
            commits=GitCommitLog(git=git),
            briefs=WorktreeBriefs(root=root, git=git, codec=plans.codec),
            patterns=plans.patterns,
            clock=plans.clock,
        )

    def open_monitor(self, path: Path) -> EpicMonitor:
        directory = locate(path).file.parent
        pages = DirectoryPageStore(directory=directory)
        return EpicMonitor(
            reader=self.open_reader(path),
            pages=pages,
            snapshots=FileSnapshotStore(directory=directory, pages=pages),
            pause=self.pause,
            notices=self.notices,
        )
