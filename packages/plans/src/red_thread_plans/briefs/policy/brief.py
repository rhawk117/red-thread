"""What makes one brief sound: whose it is, what it may change, how it is checked and by whom."""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from red_thread_plans.briefs.errors import (
    BriefPathError,
    ForeignPathError,
    InvalidRouteError,
    MismatchedTaskError,
    NoAcceptanceError,
    NoVerifyError,
    StaleBriefError,
    UnknownBriefError,
    UnknownCriterionError,
    WrongTicketError,
)
from red_thread_plans.fields import get_title_problem
from red_thread_plans.globs import describe_owned_fault, holds_path, mark_directory
from red_thread_plans.policy import SectionPolicy

if TYPE_CHECKING:
    from red_thread_plans.briefs.domain import Brief, Ticket
    from red_thread_plans.domain import Outline
    from red_thread_plans.policy import Problems

INSTALLED = re.compile(r'[\w.-]+(?::[\w.-]+)*')
MCP_TOOL = re.compile(r'mcp__[\w.-]+')
OWN_AGENTS = 'red-thread:'
NOT_AGENT = 'is not a name the Agent tool takes, such as general-purpose or plugin:agent'
OWN_AGENT = 'is an agent of red-thread, and those investigate and never build'
NOT_SKILL = 'is not a name the Skill tool takes, such as plugin:skill'
NOT_MCP_TOOL = 'is not a whole tool name, such as mcp__server__tool'


def describe_agent_fault(agent: str) -> str | None:
    if not INSTALLED.fullmatch(agent):
        return NOT_AGENT

    return OWN_AGENT if agent.startswith(OWN_AGENTS) else None


def get_agent_problem(agent: str | None) -> InvalidRouteError | None:
    reason = None if agent is None else describe_agent_fault(agent)
    if agent is None or reason is None:
        return None
    return InvalidRouteError(field='agent', name=agent, reason=reason)


@dataclass(slots=True, kw_only=True, frozen=True)
class BriefPolicy:
    brief: Brief
    ticket: Ticket
    outline: Outline
    names: frozenset[str]
    directories: frozenset[str] = frozenset()

    def get_task_problem(self) -> MismatchedTaskError | None:
        task, name = self.brief.frontmatter.task, self.brief.name
        return None if task == name else MismatchedTaskError(task=task, name=name)

    def get_ticket_problem(self) -> WrongTicketError | StaleBriefError | None:
        fields, ticket = self.brief.frontmatter, self.ticket
        if fields.ticket != ticket.number:
            return WrongTicketError(ticket=fields.ticket, expected=ticket.number)

        if fields.revision != ticket.stamp.revision:
            return StaleBriefError(revision=fields.revision, current=ticket.stamp.revision)

        return None

    def get_dependency_issues(self) -> tuple[UnknownBriefError, ...]:
        named = dict.fromkeys(self.brief.frontmatter.depends_on)
        return tuple(UnknownBriefError(dependency=name) for name in named if name not in self.names)

    def get_owned_problem(self, owned: str) -> BriefPathError | ForeignPathError | None:
        reason = describe_owned_fault(owned)
        if reason is not None:
            return BriefPathError(owned=owned, reason=reason)

        allowed = self.ticket.stamp.owns
        whole = mark_directory(owned, self.directories)
        if allowed and not any(holds_path(outer, whole) for outer in allowed):
            return ForeignPathError(owned=owned, allowed=allowed)

        return None

    def get_criterion_issues(self) -> tuple[UnknownCriterionError, ...]:
        count = len(self.ticket.criteria)
        named = dict.fromkeys(self.brief.frontmatter.meets)
        return tuple(
            UnknownCriterionError(number=number, count=count)
            for number in named
            if not 1 <= number <= count
        )

    def get_proof_issues(self) -> Problems:
        fields = self.brief.frontmatter
        acceptance = None if fields.acceptance else NoAcceptanceError()
        verify = NoVerifyError() if fields.verify is None else None
        return tuple(filter(None, (acceptance, verify)))

    def get_route_issues(self) -> Problems:
        fields = self.brief.frontmatter
        skills = (name for name in fields.skills if not INSTALLED.fullmatch(name))
        tools = (name for name in fields.mcp_tools if not MCP_TOOL.fullmatch(name))
        found = (
            get_agent_problem(fields.agent),
            *(InvalidRouteError(field='skills', name=name, reason=NOT_SKILL) for name in skills),
            *(
                InvalidRouteError(field='mcp_tools', name=name, reason=NOT_MCP_TOOL)
                for name in tools
            ),
        )
        return tuple(filter(None, found))

    def get_brief_issues(self) -> Problems:
        brief = self.brief
        headed = SectionPolicy(sections=brief.sections, outline=self.outline, stray=brief.stray)
        found = (
            self.get_task_problem(),
            self.get_ticket_problem(),
            get_title_problem(brief.frontmatter.title),
            *self.get_dependency_issues(),
            *map(self.get_owned_problem, brief.frontmatter.owns),
            *self.get_criterion_issues(),
            *self.get_proof_issues(),
            *self.get_route_issues(),
            *headed.get_section_issues(),
        )
        return tuple(filter(None, found))
