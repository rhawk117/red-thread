"""The files the plans package ships: the outlines of a plan and an epic, and an issue's words."""

from red_thread_core.packaged import load_asset

from red_thread_plans.domain import Outline
from red_thread_plans.issues.domain import IssueWording

PLANS_PACKAGE = 'red_thread_plans'
OUTLINE_FILE = 'outline.yaml'
EPIC_OUTLINE_FILE = 'epic.yaml'
ISSUE_FILE = 'issue.yaml'


def load_outline() -> Outline:
    return load_asset(PLANS_PACKAGE, OUTLINE_FILE, Outline)


def load_epic_outline() -> Outline:
    return load_asset(PLANS_PACKAGE, EPIC_OUTLINE_FILE, Outline)


def load_issue_wording() -> IssueWording:
    return load_asset(PLANS_PACKAGE, ISSUE_FILE, IssueWording)
