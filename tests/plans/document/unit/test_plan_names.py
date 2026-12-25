"""What a plan's frontmatter names: the directory it is in, the branch of its work and its cases."""

from dataclasses import dataclass

import pytest
from red_thread_plans.errors import (
    CasePathError,
    MalformedAliasError,
    MismatchedIdError,
    UnknownCaseError,
    UnknownCasePathError,
    UnlistedCaseError,
)
from red_thread_plans.packaged import load_outline
from red_thread_plans.policy import PlanPolicy, create_grounds

from tests.params import as_params
from tests.plans.document.builders import CASE_LINE, PLAN_ID, edit_plan, write_sound_plan
from tests.plans.document.harness import (
    CASE_ID,
    PLAN_PATH,
    STATE,
    create_ledger,
    create_policy,
    read_document,
)

OLD_ID = '20261126-cap-attempts'


@dataclass(slots=True, kw_only=True, frozen=True)
class RenamedPlan:
    name: str
    edits: tuple[tuple[str, str], ...]
    keeps_branch: bool
    marks: tuple[pytest.MarkDecorator, ...] = ()


@dataclass(slots=True, kw_only=True, frozen=True)
class LostCase:
    name: str
    case_id: str
    issue_type: type[object]
    advice: str
    found: str | None = None
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def traced(self) -> dict[str, str]:
        return {} if self.found is None else {'C1': self.found}


def renamed_plan_cases() -> pytest.MarkDecorator:
    accepted = (('status: draft', 'status: accepted'), ('lights: null', "lights: 'on'"))
    named = ('branch: null', 'branch: fix/cap-retries')
    return pytest.mark.parametrize(
        'renamed',
        as_params((
            RenamedPlan(name='draft', edits=(), keeps_branch=False),
            RenamedPlan(name='accepted', edits=accepted, keeps_branch=True),
            RenamedPlan(name='branch-of-its-own', edits=(*accepted, named), keeps_branch=False),
        )),
    )


def lost_case_cases() -> pytest.MarkDecorator:
    path = f'.red-thread/{CASE_ID}/case.md'
    return pytest.mark.parametrize(
        'lost',
        as_params((
            LostCase(
                name='unknown-id',
                case_id=CASE_ID,
                issue_type=UnknownCaseError,
                advice=f'is not under {STATE}/: there is no {CASE_ID}/case.md there',
            ),
            LostCase(
                name='path-to-a-case',
                case_id=path,
                found=CASE_ID,
                issue_type=CasePathError,
                advice=f'Give the id alone: {CASE_ID}.',
            ),
            LostCase(
                name='path-to-no-case',
                case_id=path,
                issue_type=UnknownCasePathError,
                advice=f'is a path that leads to no case in {STATE}/',
            ),
        )),
    )


class TestRenamedPlan:
    @renamed_plan_cases()
    def test_only_a_plan_whose_branch_the_old_id_names_is_told_to_keep_it(
        self, renamed: RenamedPlan
    ) -> None:
        edits = ((f'id: {PLAN_ID}', f'id: {OLD_ID}'), *renamed.edits)

        (issue,) = create_policy(edit_plan(write_sound_plan(CASE_ID), edits)).get_plan_issues()

        assert isinstance(issue, MismatchedIdError)
        assert (f'write branch: {OLD_ID!r} as well' in str(issue)) is renamed.keeps_branch


class TestNamedCases:
    @pytest.fixture
    def misnamed(self) -> PlanPolicy:
        text = edit_plan(write_sound_plan(CASE_ID), ((CASE_LINE, '  c1: '),))
        return PlanPolicy(
            path=PLAN_PATH,
            document=read_document(text),
            grounds=create_grounds({'c1': create_ledger()}),
            outline=load_outline(),
        )

    def create_lost_policy(self, lost: LostCase) -> PlanPolicy:
        return PlanPolicy(
            path=PLAN_PATH,
            document=read_document(write_sound_plan(lost.case_id)),
            grounds=create_grounds({}),
            missing={'C1': lost.case_id},
            traced=lost.traced,
            outline=load_outline(),
        )

    def test_a_case_under_another_key_than_its_alias_is_named_with_the_ids_it_leaves_out(
        self, misnamed: PlanPolicy
    ) -> None:
        issues = misnamed.get_plan_issues()

        assert {type(issue) for issue in issues} == {MalformedAliasError, UnlistedCaseError}
        assert isinstance(issues[0], MalformedAliasError)
        assert f'"C1: {CASE_ID}"' in str(issues[0])

    @lost_case_cases()
    def test_a_missing_case_is_named_and_its_finding_ids_are_not_checked(
        self, lost: LostCase
    ) -> None:
        (issue,) = self.create_lost_policy(lost).get_plan_issues()

        assert type(issue) is lost.issue_type
        assert str(issue).startswith(f'case C1 ({lost.case_id}) ')
        assert lost.advice in str(issue)
