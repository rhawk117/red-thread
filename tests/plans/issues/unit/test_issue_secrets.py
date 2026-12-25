"""A secret in a title, or in the reason a ticket was dropped, stops the commands that send it."""

from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_plans.issues.errors import SecretInIssueError

from tests.plans.document.builders import PLAN_ID, TITLE
from tests.plans.epics.builders import create_fields
from tests.plans.epics.memory import DOCS, EpicState, create_ticket_plan, open_epic
from tests.plans.issues.builders import create_tracked, name_issue
from tests.plans.issues.strategies import passwords, tokens
from tests.plans.issues.unit.harness import ACCEPTED, create_publisher_harness

if TYPE_CHECKING:
    from tests.plans.epics.memory import MemoryEpic
    from tests.plans.issues.unit.harness import PublisherHarness

TOKEN = 'ghp_' + 'a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8'


@pytest.mark.usefixtures('warm_publisher')
class TestSecretsInArguments:
    phrases = st.tuples(
        st.sampled_from(('', 'Rotate ')), tokens | passwords, st.sampled_from(('', ' leaked'))
    ).map(''.join)

    def name_plan(self, title: str) -> PublisherHarness:
        return create_publisher_harness(*ACCEPTED, (f'title: {TITLE}', f'title: {title}'))

    def drop_ticket(self, reason: str) -> MemoryEpic:
        tickets = {DOCS: create_fields(plan=DOCS, dropped=reason)}
        plan = create_ticket_plan(DOCS, issue=name_issue(2))
        epic = open_epic(EpicState(tickets=tickets, plans=(plan,)))
        epic.track(create_tracked(number=2))
        return epic

    @pytest.mark.regression
    @given(title=phrases)
    @example(title=f'Rotate {TOKEN}')
    @example(title='Rotate password=hunter2hunter2 Cap the attempts of each job')
    def test_a_title_with_a_secret_is_never_sent(self, title: str) -> None:
        harness = self.name_plan(title)

        with pytest.raises(SecretInIssueError, match=f'the title of plan {PLAN_ID}'):
            harness.publisher.publish()

        assert harness.bodies.files == {}

    @pytest.mark.regression
    @given(reason=phrases)
    @example(reason=f'{TOKEN} leaked')
    def test_a_dropped_ticket_is_not_closed_with_a_secret(self, reason: str) -> None:
        epic = self.drop_ticket(reason)

        with pytest.raises(SecretInIssueError, match=f'the reason ticket {DOCS} was dropped'):
            epic.publisher.publish()
