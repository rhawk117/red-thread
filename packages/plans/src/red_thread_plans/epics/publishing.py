"""Publishing an epic: its issue, one child issue for each ticket in stack order, and its close."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from red_thread_plans.epics.closing import EpicClosePolicy
from red_thread_plans.epics.writers import EpicWriter
from red_thread_plans.issues.domain import Report
from red_thread_plans.issues.errors import UnacceptedPlanError, UnpublishedError
from red_thread_plans.issues.policy import LandingPolicy
from red_thread_plans.issues.services import IssuePage, TicketWork, merge_reports

if TYPE_CHECKING:
    from red_thread_plans.epics.domain import EpicTicket
    from red_thread_plans.epics.services import EpicPlanner, SoundEpic
    from red_thread_plans.epics.stacks import WorktreeStack
    from red_thread_plans.issues.domain import IssueDraft, TrackedIssue
    from red_thread_plans.issues.services import IssueDesk

EPIC_BODY = 'epic.md'
TICKET_BODIES = 'tickets'


def name_epic(epic: SoundEpic) -> str:
    return f'epic {epic.document.frontmatter.id}'


def name_ticket(ticket: EpicTicket) -> str:
    return f'ticket {ticket.slug}'


@dataclass(slots=True, kw_only=True, frozen=True)
class EpicPublisher:
    planner: EpicPlanner
    desk: IssueDesk

    def load(self) -> SoundEpic:
        epic = self.planner.load()
        if epic.document.frontmatter.status == 'draft':
            raise UnacceptedPlanError(label=name_epic(epic))

        return epic

    def draft_epic(self, epic: SoundEpic) -> IssueDraft:
        frontmatter = epic.document.frontmatter
        scribe = self.desk.create_scribe(epic.records, frontmatter.head)
        page = IssuePage(
            label=name_epic(epic),
            file_name=EPIC_BODY,
            title=frontmatter.title,
            text=EpicWriter(epic=epic, scribe=scribe, wording=self.desk.wording).render(),
            record=self.planner.epic.path,
            url=frontmatter.issue,
        )
        return self.desk.draft(page)

    def draft_ticket(self, stack: WorktreeStack, ticket: EpicTicket) -> IssueDraft | None:
        plan = self.planner.load_plan(ticket)
        if plan is None:
            return None

        work = TicketWork(
            label=name_ticket(ticket),
            file_name=f'{TICKET_BODIES}/{ticket.slug}.md',
            plan=plan,
            place=stack.place(ticket),
            parent=stack.epic.issue,
            blocked_by=stack.list_blockers(ticket),
        )
        return self.desk.draft_ticket(work)

    def publish_ticket(self, epic: SoundEpic, stack: WorktreeStack, ticket: EpicTicket) -> Report:
        if stack.is_done(ticket):
            return Report()

        reason = stack.get_waiting_reason(ticket)
        if reason is not None:
            return Report(waiting=(reason,))

        draft = self.draft_ticket(stack, ticket)
        if draft is None:
            return Report()

        if draft.parent is None:
            body = f'its body is at {draft.body_file}'
            return Report(waiting=(f"{draft.label} goes under the epic's issue: {body}",))

        return self.desk.compare(draft, epic.issues)

    def drop_ticket(self, epic: SoundEpic, ticket: EpicTicket) -> Report:
        plan = epic.plans.get(ticket.slug)
        issue = None if plan is None else plan.issue
        if issue is None or ticket.dropped is None:
            return Report()

        tracked = self.desk.tracker.find_issue(issue)
        if tracked.is_closed:
            return Report()

        return Report(steps=(self.desk.drop(name_ticket(ticket), tracked, ticket.dropped),))

    def publish(self) -> Report:
        epic = self.load()
        if epic.document.frontmatter.status == 'done':
            return Report(notes=(f'{name_epic(epic)} is done: there is nothing to publish',))

        placed = ((stack, ticket) for stack in epic.stacks for ticket in stack.tickets)
        return merge_reports((
            self.desk.compare(self.draft_epic(epic)),
            *(self.publish_ticket(epic, stack, ticket) for stack, ticket in placed),
            *(self.drop_ticket(epic, ticket) for ticket in epic.document.dropped),
        ))

    def track_tickets(self, epic: SoundEpic) -> dict[str, TrackedIssue]:
        plans = ((ticket.slug, epic.plans.get(ticket.slug)) for ticket in epic.document.live)
        issues = ((slug, plan.issue) for slug, plan in plans if plan is not None)
        return {
            slug: self.desk.tracker.find_issue(issue) for slug, issue in issues if issue is not None
        }

    def create_landing(self, epic: SoundEpic) -> LandingPolicy:
        branches = sorted({plan.work_branch for plan in epic.plans.values()})
        return LandingPolicy(
            pulls={branch: self.desk.tracker.list_pulls(branch) for branch in branches},
            target=epic.document.frontmatter.base,
        )

    def close(self) -> Report:
        epic = self.load()
        label = name_epic(epic)
        issue = epic.document.frontmatter.issue
        if issue is None and epic.document.frontmatter.status == 'done':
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
