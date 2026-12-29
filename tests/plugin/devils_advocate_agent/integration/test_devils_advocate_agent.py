"""The reviewer reads the briefings meet-the-team shows, and its examples use checks it defines."""

import re
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path


def report_example_cases() -> pytest.MarkDecorator:
    names = ('plan', 'epic')
    return pytest.mark.parametrize('review', [pytest.param(name, id=name) for name in names])


class TestDevilsAdvocateAgent:
    briefing_block = re.compile(r'^`{3}text\n(.*?)^`{3}$', re.DOTALL | re.MULTILINE)
    briefing_field = re.compile(r'^([A-Z_]+):', re.MULTILINE)
    described_field = re.compile(r'\b([A-Z_]+):')
    defined_check = re.compile(r'^\d\. ([A-Z][a-z]+): ', re.MULTILINE)
    next_section = re.compile(r'^(?:For an? \w+ briefing:|</workflow>)$', re.MULTILINE)
    report_block = re.compile(r'^`{3}markdown\n(.*?)^`{3}$', re.DOTALL | re.MULTILINE)
    finding_row = re.compile(r'^\| (?!Where|-)[^|]+ \| ([A-Z][a-z]+) \|', re.MULTILINE)

    @pytest.fixture
    def agent_text(self, repository_root: Path) -> str:
        return repository_root.joinpath('agents', 'devils-advocate.md').read_text(encoding='utf-8')

    @pytest.fixture
    def briefings(self, repository_root: Path) -> tuple[str, ...]:
        skill = repository_root.joinpath('skills', 'agents', 'meet-the-team', 'SKILL.md')
        section = skill.read_text(encoding='utf-8').partition('\n## devils-advocate')[2]
        return tuple(self.briefing_block.findall(section.partition('\n## ')[0]))

    def find_defined_checks(self, agent_text: str, review: str) -> list[str]:
        opening = re.compile(rf'^For an? {review} briefing:$', re.MULTILINE)
        section = opening.split(agent_text)[1]
        return self.defined_check.findall(self.next_section.split(section)[0])

    def find_checks_in_example(self, agent_text: str, review: str) -> list[str]:
        reports = self.report_block.findall(agent_text)
        report = next(text for text in reports if f'review: {review}\n' in text)
        table = report.partition('## Findings\n')[2].partition('\n## ')[0]
        return self.finding_row.findall(table)

    def test_a_case_a_plan_and_an_epic_each_have_a_briefing(self, briefings: Sequence[str]) -> None:
        subjects = [self.briefing_field.findall(briefing)[0] for briefing in briefings]

        assert subjects == ['CASE', 'PLAN', 'EPIC']

    def test_agent_describes_every_field_it_is_sent(
        self, agent_text: str, briefings: Sequence[str]
    ) -> None:
        sent = {field for briefing in briefings for field in self.briefing_field.findall(briefing)}

        assert sent - set(self.described_field.findall(agent_text)) == set()

    @report_example_cases()
    def test_example_report_uses_checks_its_briefing_defines(
        self, agent_text: str, review: str
    ) -> None:
        used = set(self.find_checks_in_example(agent_text, review))

        assert used
        assert used <= set(self.find_defined_checks(agent_text, review))
