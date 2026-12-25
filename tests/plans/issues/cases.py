"""Case sets that several tests of an issue body share."""

import pytest
from red_thread_casefile.domain import FINDING_KINDS


def finding_kind_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('kind', [pytest.param(kind, id=kind) for kind in FINDING_KINDS])
