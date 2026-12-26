"""What a report asks of the owner, read back from the commands of its steps."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from red_thread_plans.issues.domain import Report


def list_closed(report: Report) -> list[str]:
    return [step.command[3] for step in report.steps]
