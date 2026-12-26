"""The epic skill links its reference, names what it loads, and its example epic is sound."""

import re
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.domain import Frontmatter
from red_thread_plans.epics.domain import EPIC_FILE, EpicDocument
from red_thread_plans.epics.policy import EpicPolicy
from red_thread_plans.epics.schemas import read_epic
from red_thread_plans.errors import UnknownCaseError
from red_thread_plans.packaged import load_epic_outline
from red_thread_plans.policy import Grounds

from tests.codec import YAML
from tests.plugin.frontmatter import read_frontmatter_lines, read_scalar

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence


def loaded_skill_cases() -> pytest.MarkDecorator:
    names = (
        'meet-the-team',
        'artifact-authoring',
        'cross-examine',
        'break-it-down',
        'game-plan',
        'publish-issues',
    )
    return pytest.mark.parametrize('skill', [pytest.param(name, id=name) for name in names])


def create_linked_plans(document: EpicDocument) -> Iterator[tuple[str, Frontmatter]]:
    epic = document.frontmatter
    for ticket in document.live:
        if ticket.plan is not None:
            plan = Frontmatter(
                id=ticket.plan, title=ticket.delivers.text, created=epic.created, epic=epic.id
            )
            yield ticket.slug, plan


def create_policy(example: str) -> EpicPolicy:
    document = read_epic(YAML, example)
    assert isinstance(document, EpicDocument), document
    return EpicPolicy(
        path=Path('.red-thread', 'epics', document.frontmatter.id, EPIC_FILE),
        document=document,
        grounds=Grounds(),
        missing=document.frontmatter.cases,
        plans=dict(create_linked_plans(document)),
        outline=load_epic_outline(),
    )


class TestEpicSkill:
    markdown_block = re.compile(r'^`{4}markdown\n(.*?)^`{4}$', re.DOTALL | re.MULTILINE)

    @pytest.fixture
    def skill_directory(self, repository_root: Path) -> Path:
        return repository_root.joinpath('skills', 'epic')

    @pytest.fixture
    def skill_file(self, skill_directory: Path) -> Path:
        return skill_directory.joinpath('SKILL.md')

    @pytest.fixture
    def skill_text(self, skill_file: Path) -> str:
        return skill_file.read_text(encoding='utf-8')

    @pytest.fixture
    def reference_names(self, skill_directory: Path) -> tuple[str, ...]:
        return tuple(sorted(path.name for path in skill_directory.glob('references/*.md')))

    @pytest.fixture
    def epic_policies(self, skill_directory: Path) -> tuple[EpicPolicy, ...]:
        text = skill_directory.joinpath('references', 'epic.md').read_text(encoding='utf-8')
        examples = self.markdown_block.findall(text)
        return tuple(map(create_policy, examples))

    def test_skill_declares_the_name_epic(self, skill_file: Path) -> None:
        assert read_scalar(read_frontmatter_lines(skill_file), 'name') == 'epic'

    def test_skill_links_every_reference(
        self, skill_text: str, reference_names: Sequence[str]
    ) -> None:
        assert [name for name in reference_names if f'(references/{name})' not in skill_text] == []

    @loaded_skill_cases()
    def test_skill_names_the_skill_to_load(self, skill_text: str, skill: str) -> None:
        assert f'`red-thread:{skill}`' in skill_text

    def test_reference_holds_an_example_with_several_worktrees(
        self, epic_policies: Sequence[EpicPolicy]
    ) -> None:
        worktrees = [
            {ticket.worktree for ticket in policy.document.live} for policy in epic_policies
        ]

        assert [len(names) > 1 for names in worktrees] == [True]

    def test_example_epic_is_sound_apart_from_its_missing_case(
        self, epic_policies: Sequence[EpicPolicy]
    ) -> None:
        issues = [issue for policy in epic_policies for issue in policy.get_epic_issues()]

        assert [issue for issue in issues if not isinstance(issue, UnknownCaseError)] == []
