"""What pull prints of a ticket: the lights, which decide whether the owner sees the briefs."""

from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.briefs.domain import Pulled
from red_thread_plans.briefs.views import write_pulled

from tests.plans.briefs.builders import create_ticket

if TYPE_CHECKING:
    from red_thread_plans.domain import Lights


def lights_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        ('lights', 'printed'),
        [
            pytest.param('on', 'lights: on', id='on'),
            pytest.param('off', 'lights: off', id='off'),
            pytest.param(None, 'lights: not set, so treat them as on', id='not-set'),
        ],
    )


@lights_cases()
def test_the_lights_are_printed_as_the_ticket_sets_them(
    lights: Lights | None, printed: str
) -> None:
    ticket = create_ticket()
    lit = ticket.replace_with(stamp=ticket.stamp.replace_with(lights=lights))

    assert printed in write_pulled(Pulled(path=Path('ticket.md'), ticket=lit)).splitlines()
