"""A plan read and checked against a case whose findings are known, for the plan tests."""

from pathlib import Path

from red_thread_casefile.domain import CaseLedger
from red_thread_plans.domain import PLAN_FILE, TICKET_HOME, PlanDocument
from red_thread_plans.packaged import load_outline
from red_thread_plans.policy import PlanPolicy, create_grounds
from red_thread_plans.schemas import read_plan

from tests.casefile.ledger.builders import create_finding
from tests.codec import YAML
from tests.plans.document.builders import PLAN_ID

CASE_ID = '20261121-retry-queue-slowdown'
STATE = Path('/repository/.red-thread')
PLAN_PATH = STATE.joinpath(TICKET_HOME, PLAN_ID, PLAN_FILE)


def create_ledger() -> CaseLedger:
    return CaseLedger(
        findings=(
            create_finding(finding_number=1, kind='known'),
            create_finding(finding_number=2, kind='decision', source='user'),
            create_finding(finding_number=3, kind='open'),
            create_finding(finding_number=4, kind='known'),
            create_finding(finding_number=5, kind='known', supersedes=('e4',)),
        )
    )


def read_document(text: str) -> PlanDocument:
    document = read_plan(YAML, text)
    assert isinstance(document, PlanDocument), document
    return document


def create_policy(text: str) -> PlanPolicy:
    return PlanPolicy(
        path=PLAN_PATH,
        document=read_document(text),
        grounds=create_grounds({'C1': create_ledger()}),
        outline=load_outline(),
    )
