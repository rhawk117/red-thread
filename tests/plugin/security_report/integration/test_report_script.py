"""report-security.sh keeps one issue: it finds the one it opened, and only that one."""

from typing import TYPE_CHECKING

import pytest

from tests.plugin.security_report.audit import TITLE, WORKFLOW_AUTHORS, create_issue

if TYPE_CHECKING:
    from tests.plugin.security_report.audit import SecurityAudit


def workflow_author_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('author', WORKFLOW_AUTHORS)


class TestReportScript:
    @workflow_author_cases()
    def test_a_passing_audit_closes_the_issue_the_workflow_opened(
        self, security_audit: SecurityAudit, author: str
    ) -> None:
        [call] = security_audit.report('success', create_issue(7, author))

        assert call.startswith('issue close 7 --reason completed')

    @workflow_author_cases()
    def test_a_failing_audit_updates_the_issue_the_workflow_opened(
        self, security_audit: SecurityAudit, author: str
    ) -> None:
        [call] = security_audit.report('failure', create_issue(7, author))

        assert call.startswith('issue edit 7 --body-file')

    def test_an_issue_somebody_else_opened_is_left_alone(
        self, security_audit: SecurityAudit
    ) -> None:
        others = (create_issue(3, 'visitor'), create_issue(4, WORKFLOW_AUTHORS[0], f'Re: {TITLE}'))

        [call] = security_audit.report('failure', *others)

        assert call.startswith(f'issue create --title {TITLE}')

    def test_a_passing_audit_without_an_issue_changes_nothing(
        self, security_audit: SecurityAudit
    ) -> None:
        assert security_audit.report('success') == []
