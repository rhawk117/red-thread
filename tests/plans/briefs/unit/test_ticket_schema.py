"""TicketSchema: what publish wrote into an issue reads back, and other issues are refused."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_plans.briefs.domain import Ticket, TicketFrontmatter
from red_thread_plans.briefs.schemas import NO_STAMP, TicketBodyFault, TicketSchema
from red_thread_plans.packaged import load_issue_wording

from tests.casefile.findings.strategies import words
from tests.codec import YAML
from tests.core.timekeeping.clock import DAY
from tests.params import as_params
from tests.plans.document.builders import CRITERION, PLAN_ID, TITLE
from tests.plans.issues.builders import name_issue, name_pull
from tests.plans.issues.unit.harness import ACCEPTED, create_publisher_harness

if TYPE_CHECKING:
    from red_thread_plans.briefs.schemas import TicketSchema as Schema

GROUND = '(C1.e1)'


@dataclass(slots=True, kw_only=True, frozen=True)
class BodyFault:
    name: str
    old: str
    new: str
    reason: str
    marks: tuple[pytest.MarkDecorator, ...] = ()


def body_fault_cases() -> pytest.MarkDecorator:
    faults = (
        BodyFault(
            name='no-block', old='red-thread ticket v1', new='notes', reason='no block for programs'
        ),
        BodyFault(
            name='another-schema',
            old='red-thread/ticket@1',
            new='red-thread/ticket@2',
            reason='red-thread/ticket@2',
        ),
        BodyFault(
            name='plan-that-climbs-out',
            old=f'plan: {PLAN_ID}',
            new='plan: ../../src',
            reason="'../../src'",
        ),
        BodyFault(
            name='broken-block', old='revision: 1\n', new='revision: one\n', reason='cannot be read'
        ),
        BodyFault(
            name='no-criterion',
            old=f'## Done when\n\n{CRITERION}',
            new='## Done when\n\nSoon.',
            reason='"Done when"',
        ),
    )
    return pytest.mark.parametrize('fault', as_params(faults))


def has_no_tag(text: str) -> bool:
    return '<' not in text


def publish_body(acceptance: str) -> str:
    harness = create_publisher_harness(*ACCEPTED, (CRITERION, acceptance))
    harness.publisher.publish()
    return harness.body


def read_ticket(schema: Schema, body: str, title: str = TITLE) -> Ticket:
    ticket = schema.create_ticket(name_issue(1), title, body)
    assert isinstance(ticket, Ticket), ticket
    return ticket


class TestTicketSchema:
    schema = TicketSchema(codec=YAML, wording=load_issue_wording())
    promises = st.lists(words.filter(has_no_tag), min_size=1, max_size=4)
    other_texts = st.text(max_size=80)

    @given(promises=promises)
    def test_each_criterion_of_the_plan_is_read_back_in_order(self, promises: list[str]) -> None:
        listed = [f'A job {promise} {GROUND}' for promise in promises]
        ticket = read_ticket(self.schema, publish_body('\n'.join(f'- {text}' for text in listed)))

        assert list(ticket.criteria) == [' '.join(text.split()) for text in listed]
        assert (ticket.stamp.plan, ticket.stamp.branch, ticket.number) == (PLAN_ID, PLAN_ID, 1)

    @given(title=words)
    @example(title='Cap: the "attempts" # of each')
    def test_a_ticket_reads_back_from_its_own_file(self, title: str) -> None:
        ticket = read_ticket(self.schema, publish_body(CRITERION), title)
        fields = TicketFrontmatter(issue=ticket.issue, title=title, read=DAY)

        assert self.schema.read(self.schema.write(fields, ticket)) == ticket

    def test_line_ends_from_the_web_change_nothing(self) -> None:
        body = publish_body(CRITERION)

        edited = read_ticket(self.schema, body.replace('\n', '\r\n'))

        assert edited == read_ticket(self.schema, body)

    def test_the_last_block_counts_when_the_text_quotes_one(self) -> None:
        body = publish_body(CRITERION)
        fold = body[body.index('<details>') :]
        quoted = fold.replace(f'plan: {PLAN_ID}', 'plan: quoted')

        assert read_ticket(self.schema, f'{quoted}\n\n{body}').stamp.plan == PLAN_ID

    @body_fault_cases()
    def test_an_issue_publish_did_not_write_is_refused(self, fault: BodyFault) -> None:
        body = publish_body(CRITERION)
        assert fault.old in body

        refused = self.schema.create_ticket(
            name_issue(1), TITLE, body.replace(fault.old, fault.new)
        )

        assert isinstance(refused, TicketBodyFault)
        assert fault.reason in refused.reason

    @given(body=other_texts)
    def test_any_other_issue_has_no_block(self, body: str) -> None:
        assert self.schema.create_ticket(name_issue(1), TITLE, body) == TicketBodyFault(
            reason=NO_STAMP
        )

    def test_a_pull_request_is_no_ticket(self) -> None:
        refused = self.schema.create_ticket(name_pull(4), TITLE, publish_body(CRITERION))

        assert isinstance(refused, TicketBodyFault)
        assert name_pull(4) in refused.reason
