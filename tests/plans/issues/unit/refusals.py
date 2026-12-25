"""The plans that neither publish nor close takes, each with the words that name its fault."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.errors import PlanRejectedError
from red_thread_plans.issues.errors import TicketOfEpicError, UnacceptedPlanError

from tests.params import as_params
from tests.plans.document.builders import CRITERION, PLAN_ID
from tests.plans.issues.unit.harness import ACCEPTED

if TYPE_CHECKING:
    from red_thread_plans.errors import PlanError

    from tests.plans.issues.unit.harness import Edit

EPIC_ID = '20261126-stop-endless-retries'


@dataclass(slots=True, kw_only=True, frozen=True)
class Refusal:
    name: str
    edits: tuple[Edit, ...]
    problem: type[PlanError]
    mentions: str
    marks: tuple[pytest.MarkDecorator, ...] = ()


def plan_standing_refusal_cases() -> pytest.MarkDecorator:
    draft = Refusal(name='draft', edits=(), problem=UnacceptedPlanError, mentions=PLAN_ID)
    ticket = Refusal(
        name='ticket-of-an-epic',
        edits=(*ACCEPTED, ('epic: null', f'epic: {EPIC_ID}')),
        problem=TicketOfEpicError,
        mentions=EPIC_ID,
    )
    unsound = Refusal(
        name='unsound',
        edits=(*ACCEPTED, (CRITERION, '- A job stops.')),
        problem=PlanRejectedError,
        mentions='names no finding',
    )
    return pytest.mark.parametrize('refusal', as_params((draft, ticket, unsound)))
