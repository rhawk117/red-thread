"""BriefPolicy: a sound brief has no fault, and each planted one is named with its facts."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_core.lines import Line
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
from red_thread_plans.briefs.policy import BriefPolicy
from red_thread_plans.errors import InvalidTitleError, MissingSectionError, StrayTextError
from red_thread_plans.packaged import load_brief_outline

from tests.params import as_params
from tests.plans.briefs.builders import AGENT, CRITERIA, OWNED, create_brief, create_ticket
from tests.plans.epics.strategies import matches_owned, owned_globs, paths

if TYPE_CHECKING:
    from red_thread_plans.briefs.domain import Brief, Ticket
    from red_thread_plans.errors import PlanError
    from red_thread_plans.policy import Problems

NAMES = frozenset({'T1', 'T2'})


@dataclass(slots=True, kw_only=True, frozen=True)
class BriefFault:
    name: str
    changes: dict[str, Any]
    issue_type: type[PlanError]
    facts: dict[str, object] = field(default_factory=dict)
    marks: tuple[pytest.MarkDecorator, ...] = ()


def brief_fault_cases() -> pytest.MarkDecorator:
    faults = (
        BriefFault(
            name='task-of-another-file',
            changes={'task': 'T9'},
            issue_type=MismatchedTaskError,
            facts={'task': 'T9'},
        ),
        BriefFault(
            name='another-ticket',
            changes={'ticket': 7, 'revision': 9},
            issue_type=WrongTicketError,
            facts={'ticket': 7, 'expected': 1},
        ),
        BriefFault(
            name='cut-from-an-older-revision',
            changes={'revision': 1},
            issue_type=StaleBriefError,
            facts={'revision': 1, 'current': 2},
        ),
        BriefFault(name='blank-title', changes={'title': ' '}, issue_type=InvalidTitleError),
        BriefFault(
            name='unknown-dependency',
            changes={'depends_on': ('T2', 'T8')},
            issue_type=UnknownBriefError,
            facts={'dependency': 'T8'},
        ),
        BriefFault(
            name='path-out-of-the-repository',
            changes={'owns': ('../other.py',)},
            issue_type=BriefPathError,
            facts={'owned': '../other.py'},
        ),
        BriefFault(
            name='criterion-the-ticket-does-not-have',
            changes={'meets': (1, len(CRITERIA) + 1)},
            issue_type=UnknownCriterionError,
            facts={'number': len(CRITERIA) + 1, 'count': len(CRITERIA)},
        ),
        BriefFault(
            name='criterion-zero',
            changes={'meets': (0,)},
            issue_type=UnknownCriterionError,
            facts={'number': 0},
        ),
        BriefFault(name='no-acceptance', changes={'acceptance': ()}, issue_type=NoAcceptanceError),
        BriefFault(name='no-verify', changes={'verify': None}, issue_type=NoVerifyError),
        BriefFault(
            name='empty-agent',
            changes={'agent': ''},
            issue_type=InvalidRouteError,
            facts={'field': 'agent'},
        ),
        BriefFault(
            name='agent-with-a-reason',
            changes={'agent': f'{AGENT} because it writes Python'},
            issue_type=InvalidRouteError,
            facts={'field': 'agent'},
        ),
        BriefFault(
            name='agent-of-red-thread',
            changes={'agent': 'red-thread:swarm:lab-rat'},
            issue_type=InvalidRouteError,
            facts={'name': 'red-thread:swarm:lab-rat'},
        ),
        BriefFault(
            name='skill-as-a-command',
            changes={'skills': ('/python-agent-tools:tasteful-python',)},
            issue_type=InvalidRouteError,
            facts={'field': 'skills'},
        ),
        BriefFault(
            name='tool-without-its-server',
            changes={'mcp_tools': ('search_python_docs',)},
            issue_type=InvalidRouteError,
            facts={'field': 'mcp_tools'},
        ),
    )
    return pytest.mark.parametrize('fault', as_params(faults))


def sound_route_cases() -> pytest.MarkDecorator:
    routes = {
        'no-agent-yet': {'agent': None},
        'built-in-agent': {'agent': 'general-purpose'},
        'agent-of-a-plugin': {'agent': AGENT, 'skills': ('python-agent-tools:tasteful-python',)},
        'tool-of-a-plugin': {
            'mcp_tools': ('mcp__plugin_python-agent-tools_python-docs-mcp__read_python_docs',)
        },
    }
    params = [pytest.param(route, id=name) for name, route in routes.items()]
    return pytest.mark.parametrize('route', params)


class TestBriefPolicy:
    def find_issues(self, brief: Brief, ticket: Ticket | None = None) -> Problems:
        policy = BriefPolicy(
            brief=brief,
            ticket=ticket or create_ticket(),
            outline=load_brief_outline(),
            names=NAMES,
        )
        return policy.get_brief_issues()

    def test_a_sound_brief_has_no_fault(self) -> None:
        assert self.find_issues(create_brief(depends_on=('T2',))) == ()

    @sound_route_cases()
    def test_a_route_names_what_the_tools_take(self, route: dict[str, Any]) -> None:
        assert self.find_issues(create_brief(**route)) == ()

    @brief_fault_cases()
    def test_each_fault_is_named_alone_with_its_facts(self, fault: BriefFault) -> None:
        (issue,) = self.find_issues(create_brief(**fault.changes))

        assert type(issue) is fault.issue_type
        assert {name: getattr(issue, name) for name in fault.facts} == fault.facts

    def test_every_unknown_brief_and_criterion_is_named(self) -> None:
        issues = self.find_issues(create_brief(depends_on=('T8', 'T9'), meets=(1, 7, 8)))

        assert [issue.dependency for issue in issues if isinstance(issue, UnknownBriefError)] == [
            'T8',
            'T9',
        ]
        assert [issue.number for issue in issues if isinstance(issue, UnknownCriterionError)] == [
            7,
            8,
        ]

    def test_text_that_nothing_reads_and_a_lost_section_are_named(self) -> None:
        brief = create_brief()
        torn = brief.replace_with(sections=brief.sections[1:], stray=Line(number=3, text='why'))

        assert tuple(map(type, self.find_issues(torn))) == (StrayTextError, MissingSectionError)

    @given(owned=owned_globs)
    def test_a_ticket_without_owned_paths_lets_a_brief_change_any(self, owned: str) -> None:
        assert self.find_issues(create_brief(owns=(owned,))) == ()

    @given(path=paths, allowed=st.lists(owned_globs, min_size=1, max_size=3).map(tuple))
    def test_a_path_the_ticket_does_not_own_is_foreign(
        self, path: str, allowed: tuple[str, ...]
    ) -> None:
        is_owned = any(matches_owned(path, owned) for owned in allowed)

        issues = self.find_issues(create_brief(owns=(path,)), create_ticket(owns=allowed))

        assert is_owned or tuple(map(type, issues)) == (ForeignPathError,)

    @pytest.mark.regression
    @given(path=paths, allowed=owned_globs)
    @example(path=OWNED, allowed='src/*.py')
    @example(path=OWNED, allowed=OWNED)
    def test_a_file_the_ticket_owns_is_not_foreign(self, path: str, allowed: str) -> None:
        issues = self.find_issues(create_brief(owns=(path,)), create_ticket(owns=(allowed,)))

        assert not matches_owned(path, allowed) or issues == ()

    def test_a_directory_is_foreign_when_the_ticket_owns_only_the_files_beside_it(self) -> None:
        policy = BriefPolicy(
            brief=create_brief(owns=('src/core',)),
            ticket=create_ticket(owns=('src/*',)),
            outline=load_brief_outline(),
            names=NAMES,
            directories=frozenset({'src', 'src/core'}),
        )

        assert tuple(map(type, policy.get_brief_issues())) == (ForeignPathError,)
