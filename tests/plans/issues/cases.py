"""Case sets and words that several tests of an issue body share."""

import pytest
from red_thread_casefile.domain import FINDING_KINDS

UNTRACKED = "is a file in the planner's checkout and is not in the repository."


def finding_kind_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('kind', [pytest.param(kind, id=kind) for kind in FINDING_KINDS])
