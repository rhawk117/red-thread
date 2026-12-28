"""The kick-off skill links its reference, names what it loads, and its example brief is sound."""

import re
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.briefs.domain import BRIEF_SCHEMA, Brief, BriefFrontmatter
from red_thread_plans.briefs.policy import BriefPolicy
from red_thread_plans.briefs.schemas import read_brief
from red_thread_plans.packaged import load_brief_outline

from tests.codec import YAML
from tests.plans.briefs.builders import create_ticket
from tests.plugin.frontmatter import read_frontmatter_lines, read_scalar

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path


def loaded_skill_cases() -> pytest.MarkDecorator:
    names = ('meet-the-team', 'cross-examine', 'break-it-down')
    return pytest.mark.parametrize('skill', [pytest.param(name, id=name) for name in names])


def field_cases() -> pytest.MarkDecorator:
    names = (field.name for field in BriefFrontmatter.fields())
    return pytest.mark.parametrize('field', [pytest.param(name, id=name) for name in names])


def read_example(text: str) -> Brief:
    brief = read_brief(YAML, 'T1', text)
    assert isinstance(brief, Brief), brief
    return brief


@pytest.fixture
def skill_directory(repository_root: Path) -> Path:
    return repository_root.joinpath('skills', 'kick-off')


class TestKickOffSkill:
    @pytest.fixture
    def reference_names(self, skill_directory: Path) -> tuple[str, ...]:
        return tuple(sorted(path.name for path in skill_directory.glob('references/*.md')))

    @pytest.fixture
    def skill_file(self, skill_directory: Path) -> Path:
        return skill_directory.joinpath('SKILL.md')

    @pytest.fixture
    def skill_text(self, skill_file: Path) -> str:
        return skill_file.read_text(encoding='utf-8')

    def test_skill_declares_its_directory_name(self, skill_file: Path) -> None:
        assert read_scalar(read_frontmatter_lines(skill_file), 'name') == 'kick-off'

    def test_skill_links_every_reference(
        self, skill_text: str, reference_names: Sequence[str]
    ) -> None:
        assert [name for name in reference_names if f'(references/{name})' not in skill_text] == []

    @loaded_skill_cases()
    def test_skill_names_the_skill_to_load(self, skill_text: str, skill: str) -> None:
        assert f'`red-thread:{skill}`' in skill_text

    def test_skill_dispatches_the_matchmaker_by_its_full_name(self, skill_text: str) -> None:
        assert '`red-thread:matchmaker`' in skill_text


class TestBriefReference:
    markdown_block = re.compile(r'^`{4}markdown\n(.*?)^`{4}$', re.DOTALL | re.MULTILINE)

    @pytest.fixture
    def reference_text(self, skill_directory: Path) -> str:
        return skill_directory.joinpath('references', 'brief.md').read_text(encoding='utf-8')

    @pytest.fixture
    def example(self, reference_text: str) -> Brief:
        (text,) = self.markdown_block.findall(reference_text)
        return read_example(text)

    @field_cases()
    def test_reference_explains_each_field_of_a_brief(
        self, reference_text: str, field: str
    ) -> None:
        rows = [line for line in reference_text.splitlines() if line.startswith('| `')]

        assert any(f'`{field}`' in row.split('|')[1] for row in rows)

    def test_the_example_brief_is_sound(self, example: Brief) -> None:
        fields = example.frontmatter
        ticket = create_ticket(owns=fields.owns, number=fields.ticket)
        policy = BriefPolicy(
            brief=example.replace_with(
                frontmatter=fields.replace_with(revision=ticket.stamp.revision)
            ),
            ticket=ticket,
            outline=load_brief_outline(),
            names=frozenset({example.name}),
        )

        assert fields.schema == BRIEF_SCHEMA
        assert policy.get_brief_issues() == ()
