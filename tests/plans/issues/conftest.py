"""The plans the publishing tests start from: refused, accepted, and published once."""

from typing import TYPE_CHECKING

import pytest

from tests.plans.issues.unit.harness import ACCEPTED, create_publisher_harness

if TYPE_CHECKING:
    from tests.plans.issues.unit.harness import PublisherHarness
    from tests.plans.issues.unit.refusals import Refusal


@pytest.fixture(scope='session')
def warm_publisher() -> PublisherHarness:
    harness = create_publisher_harness(*ACCEPTED)
    harness.publisher.publish()
    return harness


@pytest.fixture
def refused(refusal: Refusal) -> PublisherHarness:
    return create_publisher_harness(*refusal.edits)


@pytest.fixture
def accepted() -> PublisherHarness:
    return create_publisher_harness(*ACCEPTED)


@pytest.fixture
def published(accepted: PublisherHarness) -> PublisherHarness:
    accepted.publish_first_issue()
    accepted.tracker.asked.clear()
    return accepted
