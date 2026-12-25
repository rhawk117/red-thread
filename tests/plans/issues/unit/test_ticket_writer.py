"""TicketWriter: the body a session builds from, in order, with its findings explained."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from red_thread_casefile.domain import CaseLedger
from red_thread_casefile.views import Annotator
from red_thread_plans.domain import FINDING_ID, HEADING, Frontmatter, PlanDocument
from red_thread_plans.issues.domain import TicketPlace
from red_thread_plans.issues.schemas import FindingScribe, TicketStamp, TicketWriter
from red_thread_plans.packaged import load_issue_wording, load_outline
from red_thread_plans.policy import create_grounds
from red_thread_plans.schemas import read_plan, write_plan

from tests.casefile.ledger.builders import create_finding, create_valid_finding
from tests.casefile.ledger.memory import HEAD
from tests.codec import YAML
from tests.params import as_params
from tests.plans.document.builders import CREATED, PLAN_ID, create_frontmatter, fill_plan
from tests.plans.issues.cases import finding_kind_cases

if TYPE_CHECKING:
    from collections.abc import Mapping

    from red_thread_casefile.domain import FindingKind

INTENT = 'Stop a failing job from running without end.'
APPROACH = 'Count the attempts beside the job, where the queue keeps it (C1.e1).'
CRITERION = '- A job that fails five times is not run again. (C1.e1, C2.e1)'
TASK = '1. Count each attempt.'
INTERFACE = 'The queue raises CappedError.'
INVARIANT = '- No other job waits longer.'
NON_GOAL = '- A second pool of workers.'
SIGNAL = 'the count is back at zero'
WATCHED = 'a dropped job is in no log'
RISKS = f"""- R1: The count is lost on a restart.
  - signal: {SIGNAL}
  - tasks: 1
  - handling: you intervene
- R2: A dropped job leaves no trace.
  - signal: {WATCHED}
  - tasks: 1
  - handling: mitigate, by the criterion"""
SPARSE = {'Intent': INTENT, 'Approach': APPROACH, 'Acceptance': CRITERION, 'Tasks': TASK}
FULL = {
    **SPARSE,
    'Intent': f'{INTENT} It leaves C1.e2 open.',
    'Interface': INTERFACE,
    'Invariants': INVARIANT,
    'Non-goals': NON_GOAL,
    'Risks': RISKS,
}
KEPT = 'the queue keeps the attempts'
CAPPED = 'the cap is five'
PLACE = TicketPlace(
    epic='20261126-stop-endless-retries',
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
            '2 of 3',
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


def create_ledgers() -> dict[str, CaseLedger]:
    kept = create_finding(finding_number=1, kind='known', text=KEPT)
    waiting = create_finding(finding_number=2, kind='open', text='the log is rotated')
    uncited = create_finding(finding_number=3, kind='open', text='the worker has two threads')
    capped = create_finding(finding_number=1, kind='decision', text=CAPPED, source='user')
    held = CaseLedger(findings=(kept, waiting, uncited))
    return {'C1': held, 'C2': CaseLedger(findings=(capped,))}


def read_ticket(sections: Mapping[str, str]) -> PlanDocument:
    skeleton = write_plan(YAML, create_frontmatter('first-case', 'second-case'), load_outline())
    document = read_plan(YAML, fill_plan(skeleton, sections))
    assert isinstance(document, PlanDocument), document
    return document


@dataclass(slots=True, kw_only=True, frozen=True)
class Press:
    ledgers: dict[str, CaseLedger] = field(default_factory=create_ledgers)

    def render(self, document: PlanDocument, place: TicketPlace | None = None) -> str:
        wording = load_issue_wording()
        scribe = FindingScribe(
            findings=create_grounds(self.ledgers).live,
            annotator=Annotator(head=HEAD),
            wording=wording,
        )
        return TicketWriter(
            document=document, scribe=scribe, wording=wording, codec=YAML, place=place
        ).render()


def list_headings(body: str) -> list[str]:
    return [line for line in body.splitlines() if line.startswith(HEADING)]


def list_finding_lines(body: str, finding_id: str) -> list[str]:
    return [line for line in body.splitlines() if line.endswith(f'[{finding_id}]')]


def read_stamp(body: str) -> TicketStamp:
    *_, fenced = body.partition('```yaml\n')
    fields, *_ = fenced.partition('```\n')
    stamp = YAML.decode(fields, TicketStamp)
    assert isinstance(stamp, TicketStamp), stamp
    return stamp


class TestTicketBody:
    reading_order = (
        INTENT,
        PLAN_ID,
        CRITERION,
        '`queue`',
        APPROACH,
        INTERFACE,
        INVARIANT,
        NON_GOAL,
        TASK,
        SIGNAL,
        KEPT,
        'schema: ',
    )

    @pytest.fixture
    def full_body(self) -> str:
        return Press().render(read_ticket(FULL), PLACE)

    @pytest.fixture
    def sparse_body(self) -> str:
        return Press().render(read_ticket(SPARSE))

    @pytest.fixture
    def kind_body(self, kind: FindingKind) -> str:
        ledger = CaseLedger(findings=(create_valid_finding(kind),))
        return Press(ledgers={'C1': ledger, 'C2': ledger}).render(read_ticket(SPARSE))

    def test_the_sections_come_in_the_order_a_builder_reads(self, full_body: str) -> None:
        assert sorted(self.reading_order, key=full_body.index) == list(self.reading_order)

    def test_an_empty_section_has_no_heading(self, full_body: str, sparse_body: str) -> None:
        left_out = set(list_headings(full_body)) - set(list_headings(sparse_body))

        stops = load_issue_wording().stops
        assert left_out == {
            f'{HEADING}{title}' for title in ('Interface', 'Invariants', 'Non-goals', stops)
        }

    def test_only_a_risk_the_owner_takes_over_stops_the_builder(self, full_body: str) -> None:
        assert SIGNAL in full_body
        assert WATCHED not in full_body

    def test_each_cited_finding_is_explained_once(self, full_body: str) -> None:
        cited = sorted(set(FINDING_ID.findall(full_body)))

        assert cited == ['C1.e1', 'C1.e2', 'C2.e1']
        assert [len(list_finding_lines(full_body, name)) for name in cited] == [1, 1, 1]

    def test_a_finding_id_leads_to_the_finding_of_its_own_case(self, full_body: str) -> None:
        (kept,) = list_finding_lines(full_body, 'C1.e1')
        (capped,) = list_finding_lines(full_body, 'C2.e1')

        assert KEPT in kept
        assert CAPPED in capped

    @finding_kind_cases()
    def test_a_finding_shows_how_it_stands(self, kind_body: str, kind: FindingKind) -> None:
        (line,) = list_finding_lines(kind_body, 'C1.e1')

        assert load_issue_wording().kinds[kind] in line

    @ticket_place_cases()
    def test_the_place_names_the_branches_and_the_paths(self, placing: Placing) -> None:
        body = Press().render(read_ticket(SPARSE), placing.place)

        assert [words for words in placing.says if words not in body] == []
        assert [words for words in placing.leaves_out if words in body] == []


@pytest.mark.usefixtures('warm_publisher')
class TestTicketNames:
    names = st.builds(
        '{}C{}.e{}'.format,
        st.sampled_from(('', 'fix/', 'src/')),
        st.integers(min_value=1),
        st.integers(min_value=1),
    )

    def write_body(self, name: str) -> str:
        frontmatter = create_frontmatter().replace_with(branch=name)
        place = PLACE.replace_with(worktree=name, base=name, below=name, owns=(name,))
        return Press().render(PlanDocument(frontmatter=frontmatter), place)

    @pytest.mark.regression
    @given(name=names)
    @example(name='fix/C9.e9')
    def test_a_name_shaped_like_a_finding_id_cites_nothing(self, name: str) -> None:
        assert load_issue_wording().grounds not in self.write_body(name)


@pytest.mark.usefixtures('warm_publisher')
class TestTicketStamp:
    words = st.sampled_from((
        *('on', 'null', '~', '007', '1e3', '2026-12-01', '- a', 'a: b', '#1', 'src/queue.py'),
    )) | st.text(
        st.characters(exclude_categories=('Cc', 'Cs'), exclude_characters='`.'), min_size=1
    )
    frontmatters = st.builds(
        Frontmatter,
        id=words,
        title=st.just('Cap the attempts'),
        revision=st.integers(min_value=1),
        created=st.just(CREATED),
        head=st.none() | st.text('0123456789abcdef', min_size=7, max_size=40),
        lights=st.sampled_from((None, 'on', 'off')),
        branch=st.none() | words.filter(str.strip),
    )
    places = st.builds(
        TicketPlace,
        epic=words,
        worktree=words,
        position=st.just(1),
        size=st.just(2),
        base=words,
        owns=st.lists(words).map(tuple),
    )

    def read_back(self, frontmatter: Frontmatter, place: TicketPlace | None = None) -> TicketStamp:
        return read_stamp(Press().render(PlanDocument(frontmatter=frontmatter), place))

    @given(frontmatter=frontmatters)
    def test_the_block_reads_back_as_the_plan(self, frontmatter: Frontmatter) -> None:
        stamp = self.read_back(frontmatter)

        assert stamp.branch == (frontmatter.branch or frontmatter.id)
        assert (stamp.plan, stamp.revision, stamp.head, stamp.lights) == (
            frontmatter.id,
            frontmatter.revision,
            frontmatter.head,
            frontmatter.lights,
        )
        assert (stamp.epic, stamp.worktree, stamp.base, stamp.owns) == (None, None, None, ())

    @given(frontmatter=frontmatters, place=places)
    def test_the_block_reads_back_as_the_place(
        self, frontmatter: Frontmatter, place: TicketPlace
    ) -> None:
        stamp = self.read_back(frontmatter, place)

        assert (stamp.epic, stamp.worktree, stamp.base, stamp.owns) == (
            place.epic,
            place.worktree,
            place.base,
            place.owns,
        )
