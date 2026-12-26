"""PlanPolicy: a sound plan has its sections written and its criteria on live findings."""

from dataclasses import dataclass
from types import NoneType

import pytest
from red_thread_plans.errors import (
    EmptyCasesError,
    EmptySectionError,
    GroundlessCriterionError,
    InvalidBranchError,
    InvalidTitleError,
    MalformedIssueError,
    MismatchedIdError,
    MissingSectionError,
    MisspelledFindingIdError,
    NoCriteriaError,
    RetiredFindingError,
    ShorthandError,
    UnknownFindingError,
    UnlistedCaseError,
    UnsetLightsError,
    WrongFindingKindError,
)

from tests.params import as_params
from tests.plans.document.builders import (
    CRITERION,
    PLAN_ID,
    SOUND_SECTIONS,
    TITLE,
    edit_plan,
    find_line_number,
    write_sound_plan,
)
from tests.plans.document.harness import (
    CASE_ID,
    create_policy,
)

FINDING_IDS = '(C1.e1, C1.e2)'
ISSUE = 'https://github.com/example/project/issues/7'
CODE_OPENING = '- ```sh'
CODE_ITEM = f'{CODE_OPENING}\n  make test\n  ```\n  passes on a clean clone.'


@dataclass(slots=True, kw_only=True, frozen=True)
class PlanFault:
    name: str
    edits: tuple[tuple[str, str], ...]
    issue_types: tuple[type[object], ...]
    marks: tuple[pytest.MarkDecorator, ...] = ()


def create_fault(name: str, *edits: tuple[str, str], issue: type[object] = NoneType) -> PlanFault:
    found = () if issue is NoneType else (issue,)
    return PlanFault(name=name, edits=edits, issue_types=found)


def plan_policy_fault_cases() -> pytest.MarkDecorator:
    intent = SOUND_SECTIONS['Intent']
    faults = (
        create_fault('sound'),
        create_fault('groundless', (FINDING_IDS, ''), issue=GroundlessCriterionError),
        create_fault('unknown-finding-id', (FINDING_IDS, '(C1.e9)'), issue=UnknownFindingError),
        create_fault('unlisted-case', (FINDING_IDS, '(C3.e1)'), issue=UnlistedCaseError),
        create_fault('id-of-another-plan', (PLAN_ID, f'{PLAN_ID}-2'), issue=MismatchedIdError),
        create_fault('empty-id', (f'id: {PLAN_ID}', "id: ''"), issue=MismatchedIdError),
        create_fault('retired-finding-id', (FINDING_IDS, '(C1.e4)'), issue=RetiredFindingError),
        create_fault(
            'retired-finding-id-of-a-done-plan',
            ('status: draft', 'status: done'),
            ('lights: null', "lights: 'on'"),
            (FINDING_IDS, '(C1.e4)'),
        ),
        create_fault(
            'retired-finding-id-in-changes',
            ('## Changes\n', '## Changes\n\n- 2026-11-28: the cap was four (C1.e4).\n'),
        ),
        create_fault(
            'unknown-finding-id-in-changes',
            ('## Changes\n', '## Changes\n\n- 2026-11-28: the cap was four (C1.e9).\n'),
            issue=UnknownFindingError,
        ),
        create_fault('open-finding-id', (FINDING_IDS, '(C1.e3)'), issue=WrongFindingKindError),
        create_fault(
            'unknown-finding-id-in-approach',
            ('C1.e1 says', 'C1.e9 says'),
            issue=UnknownFindingError,
        ),
        create_fault('open-finding-id-in-approach', ('C1.e1 says', 'C1.e3 says')),
        create_fault('short-word-in-approach', ('C1.e1 says', 'C1.e1 says of the e2 pool')),
        create_fault(
            'short-id-apart-from-the-whole-one',
            (FINDING_IDS, '(C1.e1 known, e3 decision)'),
            issue=ShorthandError,
        ),
        create_fault(
            'misspelled-finding-id', (FINDING_IDS, '(C1.e1, c1.e3)'), issue=MisspelledFindingIdError
        ),
        create_fault(
            'misspelled-finding-id-in-approach',
            ('C1.e1 says', 'C1.e01 says'),
            issue=MisspelledFindingIdError,
        ),
        create_fault(
            'unknown-finding-id-in-interface',
            ('## Interface\n', '## Interface\n\nThe queue calls it (C1.e9).\n'),
            issue=UnknownFindingError,
        ),
        create_fault('no-interface-heading', ('## Interface\n', ''), issue=MissingSectionError),
        create_fault('missing-section', ('## Risks\n', ''), issue=MissingSectionError),
        create_fault('empty-intent', (intent, ''), issue=EmptySectionError),
        create_fault(
            'no-criterion', (CRITERION, CRITERION.removeprefix('- ')), issue=NoCriteriaError
        ),
        create_fault(
            'accepted-in-the-dark', ('status: draft', 'status: accepted'), issue=UnsetLightsError
        ),
        create_fault(
            'accepted-lights-on',
            ('status: draft', 'status: accepted'),
            ('lights: null', "lights: 'on'"),
        ),
        create_fault(
            'branch-git-refuses', ('branch: null', 'branch: cap retries'), issue=InvalidBranchError
        ),
    )
    return pytest.mark.parametrize('fault', as_params(faults))


def plan_criterion_shape_cases() -> pytest.MarkDecorator:
    claim = CRITERION.removesuffix(FINDING_IDS).rstrip()
    faults = (
        create_fault('id-on-the-next-line', (CRITERION, f'{claim}\n  {FINDING_IDS}')),
        create_fault('id-in-a-sub-list', (CRITERION, f'{claim}\n\n  - as asked {FINDING_IDS}')),
        create_fault(
            'open-question-on-the-next-line',
            (CRITERION, f'{CRITERION}\n  and the page loads (C1.e3)'),
            issue=WrongFindingKindError,
        ),
        create_fault(
            'id-in-the-paragraph-below',
            (CRITERION, f'{claim}\n\nThe owner said so {FINDING_IDS}.'),
            issue=GroundlessCriterionError,
        ),
        create_fault(
            'open-question-in-the-paragraph-below',
            (CRITERION, f'{CRITERION}\n\nThis leaves C1.e3 open.'),
        ),
        create_fault('list-in-a-code-block', (CRITERION, f'{CRITERION}\n\n~~~\n- a job\n~~~')),
        create_fault(
            'ids-below-a-comment-in-a-code-block',
            (CRITERION, f'{claim}\n~~~sh\n# show the cap\njob cap\n~~~\n{FINDING_IDS}'),
        ),
        create_fault(
            'ids-below-a-blank-line-in-a-code-block',
            (CRITERION, f'{claim}\n~~~sh\njob list\n\njob cap\n~~~\n{FINDING_IDS}'),
        ),
        create_fault(
            'ids-below-a-heading',
            (CRITERION, f'{claim}\n### Why\n{FINDING_IDS}'),
            issue=GroundlessCriterionError,
        ),
        create_fault('opens-with-a-code-block', (CRITERION, f'{CODE_ITEM} {FINDING_IDS}')),
        create_fault(
            'second-one-opens-with-a-code-block',
            (CRITERION, f'{CRITERION}\n{CODE_ITEM}'),
            issue=GroundlessCriterionError,
        ),
        create_fault(
            'nothing-but-a-code-block',
            (CRITERION, f'- ~~~\n  make test {FINDING_IDS}\n  ~~~'),
            issue=GroundlessCriterionError,
        ),
    )
    return pytest.mark.parametrize('fault', as_params(faults))


def plan_title_fault_cases() -> pytest.MarkDecorator:
    titles = {'empty': "''", 'blank': "' '", 'two-lines': r'"Cap the attempts\nof each job"'}
    faults = (
        create_fault(name, (f'title: {TITLE}', f'title: {written}'), issue=InvalidTitleError)
        for name, written in titles.items()
    )
    return pytest.mark.parametrize('fault', as_params(faults))


def plan_issue_link_cases() -> pytest.MarkDecorator:
    refused = (MalformedIssueError,)
    links = {
        'issue': (ISSUE, ()),
        'enterprise-host': ('https://git.example.com/team/project/issues/12', ()),
        'pull-request': ('https://github.com/example/project/pull/7', refused),
        'comment': (f'{ISSUE}#issuecomment-1', refused),
        'bare-number': ("'7'", refused),
        'empty': ("''", refused),
    }
    faults = (
        PlanFault(name=name, edits=(('issue: null', f'issue: {written}'),), issue_types=found)
        for name, (written, found) in links.items()
    )
    return pytest.mark.parametrize('fault', as_params(faults))


class TestPlanPolicy:
    def find_issue_types(self, text: str) -> tuple[type[object], ...]:
        return tuple(map(type, create_policy(text).get_plan_issues()))

    @plan_policy_fault_cases()
    def test_each_fault_is_named_and_a_sound_plan_has_none(self, fault: PlanFault) -> None:
        text = edit_plan(write_sound_plan(CASE_ID), fault.edits)

        assert self.find_issue_types(text) == fault.issue_types

    @plan_criterion_shape_cases()
    def test_a_criterion_is_the_whole_of_its_list_item(self, fault: PlanFault) -> None:
        text = edit_plan(write_sound_plan(CASE_ID), fault.edits)

        assert self.find_issue_types(text) == fault.issue_types

    @plan_title_fault_cases()
    def test_a_title_no_issue_could_take_is_refused(self, fault: PlanFault) -> None:
        text = edit_plan(write_sound_plan(CASE_ID), fault.edits)

        assert self.find_issue_types(text) == fault.issue_types

    @plan_issue_link_cases()
    def test_only_the_link_of_an_issue_is_taken_as_one(self, fault: PlanFault) -> None:
        text = edit_plan(write_sound_plan(CASE_ID), fault.edits)

        assert self.find_issue_types(text) == fault.issue_types

    def test_an_unfit_finding_id_names_the_line_of_its_criterion(self) -> None:
        text = edit_plan(write_sound_plan(CASE_ID), ((FINDING_IDS, '(C1.e3)'),))

        issues = create_policy(text).get_plan_issues()

        assert [issue.line for issue in issues if isinstance(issue, WrongFindingKindError)] == [
            find_line_number(text, CRITERION.replace(FINDING_IDS, '(C1.e3)'))
        ]

    def test_a_criterion_that_opens_with_a_code_block_is_named_by_its_first_line(self) -> None:
        text = edit_plan(write_sound_plan(CASE_ID), ((CRITERION, CODE_ITEM),))

        issues = create_policy(text).get_plan_issues()

        assert [issue.line for issue in issues if isinstance(issue, GroundlessCriterionError)] == [
            find_line_number(text, CODE_OPENING)
        ]

    def test_a_plan_with_no_case_is_refused_for_that_alone(self) -> None:
        assert self.find_issue_types(write_sound_plan()) == (EmptyCasesError,)
