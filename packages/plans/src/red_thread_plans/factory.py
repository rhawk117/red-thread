"""The edge: builds a planner or a publisher over one plan.md, the cases beside it, git and gh."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from red_thread_casefile.domain import STATE_DIRECTORY, build_case_id
from red_thread_core.codec import create_yaml_codec
from red_thread_core.dto import DTO
from red_thread_core.places import find_placement, make_absolute
from red_thread_core.redaction import create_secret_patterns
from red_thread_core.store import DirectoryPageStore, GitSourceTree
from red_thread_core.timekeeping import SystemClock

from red_thread_plans.errors import MisplacedFileError
from red_thread_plans.issues.services import IssueDesk, PlanPublisher
from red_thread_plans.issues.store import GH, GhIssueTracker
from red_thread_plans.packaged import load_issue_wording, load_outline
from red_thread_plans.services import Planner
from red_thread_plans.store import DirectoryCaseShelf, FilePlanRepository, is_placed

if TYPE_CHECKING:
    from red_thread_core.codec import Codec
    from red_thread_core.redaction import SecretPatterns
    from red_thread_core.timekeeping import Clock

    from red_thread_plans.domain import Outline

BODY_HOME = 'out'


class Placement(DTO, frozen=True, kw_only=True, gc=False):
    file: Path
    state: Path
    root: Path


def locate(path: Path) -> Placement:
    found = find_placement(path, STATE_DIRECTORY)
    if found is None or not is_placed(found.path):
        raise MisplacedFileError(path=make_absolute(path))

    return Placement(file=found.path, state=found.state, root=found.root)


@dataclass(slots=True, kw_only=True, frozen=True)
class Plans:
    clock: Clock = field(default_factory=SystemClock)
    outline: Outline = field(default_factory=load_outline)
    codec: Codec = field(default_factory=create_yaml_codec)
    patterns: SecretPatterns = field(default_factory=create_secret_patterns)
    gh: str = GH

    def build_id(self, label: str) -> str:
        return build_case_id(self.clock.now(), self.patterns.scrub_text(label))

    def open_planner(self, path: Path) -> Planner:
        placement = locate(path)
        return Planner(
            shelf=DirectoryCaseShelf(state=placement.state, codec=self.codec),
            plan=FilePlanRepository(path=placement.file),
            tree=GitSourceTree(root=placement.root),
            clock=self.clock,
            outline=self.outline,
            codec=self.codec,
        )

    def open_desk(self, path: Path) -> IssueDesk:
        placement = locate(path)
        return IssueDesk(
            tracker=GhIssueTracker(root=placement.root, program=self.gh),
            bodies=DirectoryPageStore(directory=placement.file.parent, home=BODY_HOME),
            patterns=self.patterns,
            wording=load_issue_wording(),
            codec=self.codec,
        )

    def open_publisher(self, path: Path) -> PlanPublisher:
        return PlanPublisher(planner=self.open_planner(path), desk=self.open_desk(path))
