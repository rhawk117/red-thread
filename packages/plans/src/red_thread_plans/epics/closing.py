"""When an epic is finished: each ticket landed on the base branch, and every issue closed."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from red_thread_casefile.domain import STATE_DIRECTORY

from red_thread_plans.domain import PLAN_FILE, TICKET_HOME
from red_thread_plans.epics.stacks import NO_PLAN
from red_thread_plans.issues.commands import write_epic_close
from red_thread_plans.issues.domain import Report
from red_thread_plans.issues.landing import ClosePolicy

if TYPE_CHECKING:
    from collections.abc import Mapping

    from red_thread_plans.epics.domain import EpicTicket
    from red_thread_plans.epics.services import SoundEpic
    from red_thread_plans.issues.domain import TrackedIssue
    from red_thread_plans.issues.landing import LandingPolicy


def name_record(ticket: EpicTicket) -> str:
    return f'{STATE_DIRECTORY}/{TICKET_HOME}/{ticket.plan}/{PLAN_FILE}'


@dataclass(slots=True, kw_only=True, frozen=True)
class EpicClosePolicy:
    epic: SoundEpic
    record: str
    own: TrackedIssue
    tracked: Mapping[str, TrackedIssue]
    landing: LandingPolicy
    has_open_drops: bool = False

    def is_settled(self, ticket: EpicTicket) -> bool:
        plan = self.epic.plans.get(ticket.slug)
        if plan is None:
            return False

        tracked = self.tracked.get(ticket.slug)
        if tracked is None or not tracked.is_closed:
            return tracked is None and plan.status == 'done'

        landing_problem = self.landing.get_landing_problem(plan.work_branch)
        return plan.status == 'done' or landing_problem is None

    def report_ticket(self, ticket: EpicTicket) -> Report:
        label = f'ticket {ticket.slug}'
        plan = self.epic.plans.get(ticket.slug)
        tracked = self.tracked.get(ticket.slug)
        if plan is None:
            return Report(waiting=(f'{label} {NO_PLAN}',))

        if tracked is None and plan.status == 'done':
            return Report()

        if tracked is None:
            return Report(waiting=(f'{label} has no issue yet: run publish',))

        return ClosePolicy(
            label=label,
            record=name_record(ticket),
            branch=plan.work_branch,
            tracked=tracked,
            landing=self.landing,
            is_done=plan.status == 'done',
        ).report

    def report_epic(self) -> Report:
        frontmatter = self.epic.document.frontmatter
        label = f'epic {frontmatter.id}'
        live = self.epic.document.live
        if self.has_open_drops or not all(map(self.is_settled, live)):
            return Report(waiting=(f'{label} closes once the issue of every ticket is closed',))

        ended = 'landed' if live else 'was dropped'
        finished = f'every ticket of {label} {ended}: write status: done in {self.record}'
        step = write_epic_close(label, self.own.url, is_landed=bool(live))
        return Report(
            steps=() if self.own.is_closed else (step,),
            notes=() if frontmatter.status == 'done' else (finished,),
        )

    def report_tickets(self) -> tuple[Report, ...]:
        return tuple(map(self.report_ticket, self.epic.document.live))
