"""Publishing an epic: its issue, one child issue for each ticket in stack order, and its close."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from red_thread_plans.epics.closing import EpicClosePolicy
from red_thread_plans.epics.errors import EpicRejectedError
from red_thread_plans.epics.pages import EpicPages
from red_thread_plans.issues.domain import Report
from red_thread_plans.issues.errors import UnacceptedPlanError, UnpublishedError
from red_thread_plans.issues.services import merge_reports

if TYPE_CHECKING:
    from red_thread_plans.epics.domain import EpicTicket
    from red_thread_plans.epics.services import EpicPlanner, SoundEpic
    from red_thread_plans.epics.stacks import WorktreeStack
    from red_thread_plans.issues.domain import TrackedIssue
    from red_thread_plans.issues.landing import LandingPolicy
    from red_thread_plans.issues.services import IssueDesk


@dataclass(slots=True, kw_only=True, frozen=True)
class EpicPublisher:
    planner: EpicPlanner
    desk: IssueDesk

    def open_pages(self, epic: SoundEpic) -> EpicPages:
        return EpicPages(epic=epic, planner=self.planner, desk=self.desk)

    def check(self) -> SoundEpic:
        epic = self.planner.check()
        if epic.document.frontmatter.is_done:
            return epic

        if problems := self.open_pages(epic).get_page_issues():
            raise EpicRejectedError(problems=problems)

        return epic

    def load(self, *, allows_retired: bool = False) -> SoundEpic:
        epic = self.planner.load(allows_retired=allows_retired)
        frontmatter = epic.document.frontmatter
        if frontmatter.status == 'draft':
            raise UnacceptedPlanError(label=frontmatter.label)

        return epic

    def publish_ticket(self, epic: SoundEpic, stack: WorktreeStack, ticket: EpicTicket) -> Report:
        if stack.is_done(ticket):
            return Report()

        line = stack.get_waiting_line(ticket)
        if line is not None:
            return Report(waiting=(line,))

        draft = self.desk.draft_ticket(self.open_pages(epic).open_work(stack, ticket))
        if draft.parent is None:
            body = f'its body is at {draft.body_file}'
            return Report(waiting=(f"{draft.label} goes under the epic's issue: {body}",))

        return self.desk.compare(draft, epic.undone_issues)

    def drop_ticket(self, epic: SoundEpic, ticket: EpicTicket) -> Report:
        plan = epic.plans.get(ticket.slug)
        issue = None if plan is None else plan.issue
        if issue is None or ticket.dropped is None:
            return Report()

        tracked = self.desk.tracker.find_issue(issue)
        if tracked.is_closed:
            return Report()

        return Report(steps=(self.desk.drop(ticket.label, tracked, ticket.dropped),))

    def publish(self) -> Report:
        epic = self.load()
        frontmatter = epic.document.frontmatter
        if frontmatter.is_done:
            return Report(notes=(f'{frontmatter.label} is done: there is nothing to publish',))

        own = self.desk.draft(self.open_pages(epic).compose_epic())
        return merge_reports((
            self.desk.compare(own),
            *(self.publish_ticket(epic, stack, ticket) for stack, ticket in epic.placed),
            *(self.drop_ticket(epic, ticket) for ticket in epic.document.dropped),
        ))

    def track_tickets(self, epic: SoundEpic) -> dict[str, TrackedIssue]:
        plans = ((ticket.slug, epic.plans.get(ticket.slug)) for ticket in epic.document.live)
        issues = ((slug, plan.issue) for slug, plan in plans if plan is not None)
        return {
            slug: self.desk.tracker.find_issue(issue) for slug, issue in issues if issue is not None
        }

    def create_landing(self, epic: SoundEpic) -> LandingPolicy:
        document = epic.document
        live_last = (epic.plans.get(ticket.slug) for ticket in (*document.dropped, *document.live))
        created = {plan.work_branch: plan.created for plan in live_last if plan is not None}
        return self.desk.read_landing(created, document.frontmatter.base)

    def close(self) -> Report:
        epic = self.load(allows_retired=True)
        frontmatter = epic.document.frontmatter
        label, issue = frontmatter.label, frontmatter.issue
        if issue is None and frontmatter.is_done:
            return Report(notes=(f'{label} is done and has no issue: there is nothing to close',))

        if issue is None:
            raise UnpublishedError(label=label)

        drops = [self.drop_ticket(epic, ticket) for ticket in epic.document.dropped]
        policy = EpicClosePolicy(
            epic=epic,
            record=str(self.planner.epic.path),
            own=self.desk.tracker.find_issue(issue),
            tracked=self.track_tickets(epic),
            landing=self.create_landing(epic),
            has_open_drops=any(drop.steps for drop in drops),
        )
        return merge_reports((*policy.report_tickets(), *drops, policy.report_epic()))
