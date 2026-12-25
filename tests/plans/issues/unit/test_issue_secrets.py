"""A secret in a title, a finding or the reason of a drop stops the commands that send it."""

from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_plans.issues.errors import SecretInIssueError

from tests.params import as_labelled_params
from tests.plans.document.builders import PLAN_ID, SOUND_SECTIONS, TITLE
from tests.plans.epics.builders import create_fields
from tests.plans.epics.memory import DOCS, EpicState, create_ticket_plan, open_epic
from tests.plans.issues.builders import create_tracked, name_issue
from tests.plans.issues.strategies import passwords, tokens
from tests.plans.issues.unit.harness import ACCEPTED, create_publisher_harness

if TYPE_CHECKING:
    from tests.plans.epics.memory import MemoryEpic
    from tests.plans.issues.unit.harness import PublisherHarness

TOKEN = 'ghp_' + 'a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8'
MARKED_KEY = 'sk-ant-' + '_a1B2c3D4-_e5F6g7H8-_i9J0k1L2_-m3N4'
ESCAPED_JSON = r'curl -d "{\"user\": \"$USER\", \"password\": \"$WORKER_PASSWORD\"}" localhost'


def escaped_json_cases() -> pytest.MarkDecorator:
    samples = {
        'fence': f'Sign in:\n\n```sh\n{ESCAPED_JSON}\n```',
        'fence-in-a-quote': f'> ```sh\n> {ESCAPED_JSON}\n> ```',
        'code-span': f'It runs `{ESCAPED_JSON}`.',
    }
    return pytest.mark.parametrize('sample', as_labelled_params(samples))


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


@pytest.mark.usefixtures('warm_publisher')
class TestSecretsInFindings:
    keys = st.from_regex(r'sk-ant-[A-Za-z0-9_-]{24,40}', fullmatch=True)

    def state_finding(self, text: str) -> PublisherHarness:
        harness = create_publisher_harness(*ACCEPTED)
        harness.reword_first_finding(text)
        return harness

    @pytest.mark.regression
    @given(key=keys)
    @example(key=MARKED_KEY)
    def test_a_key_that_markdown_would_escape_is_never_sent(self, key: str) -> None:
        harness = self.state_finding(f'the worker signs in with {key}')

        with pytest.raises(SecretInIssueError, match=f'the body of plan {PLAN_ID}'):
            harness.publisher.publish()

        assert harness.bodies.files == {}


class TestEscapedSamples:
    @pytest.fixture
    def harness(self, sample: str) -> PublisherHarness:
        return create_publisher_harness(*ACCEPTED, (SOUND_SECTIONS['Approach'], sample))

    @escaped_json_cases()
    def test_escaped_json_in_code_is_sent_as_it_is(
        self, harness: PublisherHarness, sample: str
    ) -> None:
        harness.publisher.publish()

        assert sample in harness.body
