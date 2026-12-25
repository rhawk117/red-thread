"""The Risks section: what is read from each line, and what makes a listed risk refused."""

import string
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from red_thread_plans.errors import (
    IncompleteRiskError,
    StrayRiskError,
    UnknownHandlingError,
    UnknownRiskTaskError,
)

from tests.params import as_params
from tests.plans.document.builders import find_line_number
from tests.plans.document.harness import create_policy, read_document
from tests.plans.document.risks import (
    HANDLING,
    HEAD_LINE,
    SECOND_HEAD,
    SECOND_RISK,
    SIGNAL,
    SOUND_RISK,
    TASKS,
    write_handling,
    write_risky_plan,
)

if TYPE_CHECKING:
    from red_thread_plans.domain import Risk
    from red_thread_plans.errors import PlanError


@dataclass(slots=True, kw_only=True, frozen=True)
class SoundRisks:
    name: str
    body: str
    names: tuple[str, ...]
    marks: tuple[pytest.MarkDecorator, ...] = ()


@dataclass(slots=True, kw_only=True, frozen=True)
class RiskFault:
    name: str
    body: str
    problem: type[PlanError]
    line: str
    mentions: tuple[str, ...]
    marks: tuple[pytest.MarkDecorator, ...] = ()


@dataclass(slots=True, kw_only=True, frozen=True)
class HandlingChoice:
    name: str
    handling: str
    stops_work: bool
    marks: tuple[pytest.MarkDecorator, ...] = ()


def plan_risk_sound_cases() -> pytest.MarkDecorator:
    blank = SoundRisks(name='empty-section', body='', names=())
    prose = SoundRisks(name='none-as-prose', body='None: the review found no risk.', names=())
    one = SoundRisks(name='one-risk', body=SOUND_RISK, names=('R1',))
    two = SoundRisks(name='two-risks', body=f'{SOUND_RISK}\n{SECOND_RISK}', names=('R1', 'R2'))
    apart = SoundRisks(
        name='blank-line-between', body=f'{SOUND_RISK}\n\n{SECOND_RISK}', names=('R1', 'R2')
    )
    bare = SoundRisks(name='bare-none', body='None.', names=())
    every_task = SoundRisks(
        name='all-tasks', body=SOUND_RISK.replace(TASKS, '  - tasks: all'), names=('R1',)
    )
    return pytest.mark.parametrize(
        'risks', as_params((blank, prose, bare, one, two, apart, every_task))
    )


def plan_risk_fault_cases() -> pytest.MarkDecorator:
    stray = '- a job may be lost'
    unnamed = HEAD_LINE.replace('R1: ', '')
    lost_task = SECOND_RISK.replace('tasks: 2', 'tasks: 2, 9')
    loose = 'The review found this one.'
    heading = '### R1: A dropped job leaves no trace.'
    faults = (
        RiskFault(
            name='risk-as-a-heading',
            body=f'{heading}\n\n**Handling:** you intervene',
            problem=StrayRiskError,
            line=heading,
            mentions=('R1: ', 'None'),
        ),
        RiskFault(
            name='heading-below-a-risk',
            body=f'{SOUND_RISK}\n{heading}',
            problem=StrayRiskError,
            line=heading,
            mentions=('R1: ',),
        ),
        RiskFault(
            name='paragraph-above-a-risk',
            body=f'{loose}\n\n{SOUND_RISK}',
            problem=StrayRiskError,
            line=loose,
            mentions=('R1: ',),
        ),
        RiskFault(
            name='paragraph-below-a-risk',
            body=f'{SOUND_RISK}\n\n{loose}\n\n{SECOND_RISK}',
            problem=StrayRiskError,
            line=loose,
            mentions=('R1: ',),
        ),
        RiskFault(
            name='paragraph-below-none',
            body=f'None.\n\n{loose}',
            problem=StrayRiskError,
            line=loose,
            mentions=('R1: ',),
        ),
        RiskFault(
            name='stray-item',
            body=f'{SOUND_RISK}\n{stray}',
            problem=StrayRiskError,
            line=stray,
            mentions=('R1: ',),
        ),
        RiskFault(
            name='risk-without-a-name',
            body=SOUND_RISK.replace(HEAD_LINE, unnamed),
            problem=StrayRiskError,
            line=unnamed,
            mentions=('R1: ',),
        ),
        RiskFault(
            name='no-signal',
            body=SOUND_RISK.replace(f'{SIGNAL}\n', ''),
            problem=IncompleteRiskError,
            line=HEAD_LINE,
            mentions=('R1', 'signal'),
        ),
        RiskFault(
            name='only-a-signal',
            body=f'{HEAD_LINE}\n{SIGNAL}',
            problem=IncompleteRiskError,
            line=HEAD_LINE,
            mentions=('R1', 'tasks', 'handling'),
        ),
        RiskFault(
            name='part-with-no-text',
            body=SOUND_RISK.replace(TASKS, '  - tasks:'),
            problem=IncompleteRiskError,
            line=HEAD_LINE,
            mentions=('R1', 'tasks'),
        ),
        RiskFault(
            name='unknown-handling',
            body=write_handling('watch it'),
            problem=UnknownHandlingError,
            line=HEAD_LINE,
            mentions=('R1', 'watch it'),
        ),
        RiskFault(
            name='unknown-task-of-the-second-risk',
            body=f'{SOUND_RISK}\n{lost_task}',
            problem=UnknownRiskTaskError,
            line=SECOND_HEAD,
            mentions=('R2', 'task 9'),
        ),
    )
    return pytest.mark.parametrize('fault', as_params(faults))


def risk_handling_choice_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'choice',
        as_params((
            HandlingChoice(name='accept', handling='accept', stops_work=False),
            HandlingChoice(name='mitigate', handling='mitigate, by task 2', stops_work=False),
            HandlingChoice(name='you-intervene', handling='you intervene', stops_work=True),
            HandlingChoice(name='capital', handling='You intervene, by phone', stops_work=True),
        )),
    )


class TestReadRisks:
    phrases = st.lists(st.text(string.ascii_letters, min_size=1), min_size=1, max_size=6)

    def read_risk(self, subject: str, signal: str) -> Risk:
        body = f'- R1: {subject}\n  - signal: {signal}\n{TASKS}\n{HANDLING}'
        (risk,) = read_document(write_risky_plan(body)).risks
        return risk

    @given(subject=phrases, signal=phrases)
    def test_a_wrapped_risk_reads_like_one_written_on_a_line(
        self, subject: list[str], signal: list[str]
    ) -> None:
        wrapped = self.read_risk('\n  '.join(subject), '\n    '.join(signal))

        assert (wrapped.subject, wrapped.signal) == (' '.join(subject), ' '.join(signal))
        assert wrapped == self.read_risk(wrapped.subject, wrapped.signal)

    def test_each_risk_keeps_its_own_line_and_tasks(self) -> None:
        text = write_risky_plan(f'{SOUND_RISK}\n{SECOND_RISK}')

        assert [(risk.name, risk.line, risk.tasks) for risk in read_document(text).risks] == [
            ('R1', find_line_number(text, HEAD_LINE), (1, 2)),
            ('R2', find_line_number(text, SECOND_HEAD), (2,)),
        ]

    @risk_handling_choice_cases()
    def test_only_a_risk_the_owner_takes_over_stops_work(self, choice: HandlingChoice) -> None:
        (risk,) = read_document(write_risky_plan(write_handling(choice.handling))).risks

        assert risk.stops_work is choice.stops_work


class TestRiskIssues:
    def find_issues(self, body: str) -> tuple[PlanError, ...]:
        return create_policy(write_risky_plan(body)).get_plan_issues()

    @plan_risk_sound_cases()
    def test_a_sound_section_has_no_issue(self, risks: SoundRisks) -> None:
        assert self.find_issues(risks.body) == ()
        document = read_document(write_risky_plan(risks.body))
        assert tuple(risk.name for risk in document.risks) == risks.names

    @risk_handling_choice_cases()
    def test_each_handling_the_owner_may_choose_is_taken(self, choice: HandlingChoice) -> None:
        assert self.find_issues(write_handling(choice.handling)) == ()

    @plan_risk_fault_cases()
    def test_a_fault_is_the_only_issue_and_names_its_risk(self, fault: RiskFault) -> None:
        (issue,) = self.find_issues(fault.body)

        line = find_line_number(write_risky_plan(fault.body), fault.line)
        assert isinstance(issue, fault.problem)
        assert str(issue).startswith(f'line {line}: ')
        assert [word for word in fault.mentions if word not in str(issue)] == []
