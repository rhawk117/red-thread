"""Where a ticket sits in its epic, each with the words its body says and leaves out."""

from dataclasses import dataclass

import pytest
from red_thread_plans.issues.domain import TicketPlace

from tests.params import as_params

PLACE = TicketPlace(
    epic='20261126-stop-endless-retries',
    slug='cap-attempts',
    worktree='queue',
    position=2,
    size=3,
    base='count-attempts',
    below='Count the attempts',
    owns=('src/queue.py', 'src/retry.py'),
)


@dataclass(slots=True, kw_only=True, frozen=True)
class Placing:
    name: str
    place: TicketPlace | None
    says: tuple[str, ...]
    leaves_out: tuple[str, ...] = ()
    marks: tuple[pytest.MarkDecorator, ...] = ()


def ticket_place_cases() -> pytest.MarkDecorator:
    bottom = PLACE.replace_with(position=1, base='main', below=None)
    alone = Placing(
        name='alone', place=None, says=('the default branch',), leaves_out=('Worktree', '2 of 3')
    )
    stacked = Placing(
        name='on-another-ticket',
        place=PLACE,
        says=(
            'cut from `count-attempts`',
            'into `count-attempts`',
            '`queue`',
            'ticket `cap-attempts`, 2 of 3',
            '"Count the attempts"',
            '`src/queue.py`, `src/retry.py`',
        ),
        leaves_out=('the default branch',),
    )
    first = Placing(
        name='at-the-bottom',
        place=bottom,
        says=('cut from `main`', '1 of 3'),
        leaves_out=('on top of', 'the default branch'),
    )
    typed = Placing(
        name='on-a-ticket-with-a-type-in-its-title',
        place=PLACE.replace_with(below='Return a List<Job>'),
        says=(r'"Return a List\<Job>"',),
    )
    return pytest.mark.parametrize('placing', as_params((alone, stacked, first, typed)))
