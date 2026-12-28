"""hooks/progress.py and its wiring: what it logs beside a brief, and what it leaves alone."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from red_thread_plans.progress.domain import EVENT_FILE

from tests.casefile.ledger.git_repository import GitRepository, create_empty_repository
from tests.codec import JSON, decode_json
from tests.params import as_labelled_params, as_params
from tests.plugin.progress_hook.hook import (
    AGENT_ID,
    CODER,
    BriefedTree,
    ProgressHook,
    create_dispatch,
    create_turn,
    write_prompt,
)

if TYPE_CHECKING:
    from tests.plugin.progress_hook.hook import Payload

PATH = 'PATH'
DISPATCH_FILE = Path('skills/kick-off/references/brief.md')
DISPATCH = 'Do the task in '
WAITING = timedelta(minutes=5)
WIRED: dict[str, list[str | None]] = {
    'PreToolUse': ['Agent'],
    'PostToolUse': ['Agent'],
    'PostToolUseFailure': ['Agent'],
    'SubagentStart': [None],
    'SubagentStop': [None],
}


@dataclass(slots=True, kw_only=True, frozen=True)
class Course:
    name: str
    payloads: tuple[Payload, ...]
    events: tuple[str, ...]
    marks: tuple[pytest.MarkDecorator, ...] = ()


def fill(payload: Payload, brief: Path) -> Payload:
    text = JSON.encode_text(payload).replace(PATH, str(brief))
    return decode_json(text, dict[str, object])


def course_cases() -> pytest.MarkDecorator:
    prompt = f'{DISPATCH}{PATH}. Read that file first.'
    here = Path()
    handed_out = create_dispatch('PreToolUse', prompt)
    completed = create_dispatch('PostToolUse', prompt, 'completed')
    launched = create_dispatch('PostToolUse', prompt, 'async_launched')
    started, stopped = create_turn('SubagentStart', here), create_turn('SubagentStop', here)
    courses = (
        Course(
            name='foreground',
            payloads=(handed_out, started, stopped, completed),
            events=('handed_out', 'returned'),
        ),
        Course(
            name='foreground-sent-back',
            payloads=(handed_out, completed, started, stopped),
            events=('handed_out', 'returned', 'resumed', 'returned'),
        ),
        Course(
            name='background',
            payloads=(handed_out, launched, stopped),
            events=('handed_out', 'launched', 'returned'),
        ),
        Course(
            name='failed',
            payloads=(handed_out, create_dispatch('PostToolUseFailure', prompt)),
            events=('handed_out', 'failed'),
        ),
        Course(
            name='another-agent-stops',
            payloads=(handed_out, launched, create_turn('SubagentStop', here, 'other')),
            events=('handed_out', 'launched'),
        ),
    )
    return pytest.mark.parametrize('course', as_params(courses))


def worded_prompt_cases() -> pytest.MarkDecorator:
    prompts = {
        'after-a-checkout': f'Run `git checkout --detach a1b2` first. {DISPATCH}{PATH}. Go.',
        'on-the-line-after-a-checkout': (
            f'Run `git checkout --detach a1b2` first.\n{DISPATCH}{PATH}. Go.'
        ),
        'after-a-code-block': f'Set it up:\n\n```sh\nmake sync\n```\n\n{DISPATCH}{PATH}.',
        'on-a-later-line': f'You build one task.\n{DISPATCH}{PATH}\n',
        'in-backticks': f'{DISPATCH}`{PATH}`.',
        'in-quotes': f'{DISPATCH}"{PATH}".',
    }
    return pytest.mark.parametrize('prompt', as_labelled_params(prompts))


def other_dispatch_cases() -> pytest.MarkDecorator:
    by_an_agent = create_dispatch('PreToolUse', f'{DISPATCH}{PATH}')
    dispatches = {
        'other-words': create_dispatch('PreToolUse', f'Pick an agent for {PATH}'),
        'no-such-brief': create_dispatch(
            'PreToolUse', f'{DISPATCH}{PATH}'.replace('PATH', '/x/T1.md')
        ),
        'a-path-that-goes-on': create_dispatch('PreToolUse', f'{DISPATCH}{PATH}/../ticket.md'),
        'relative-path': create_dispatch('PreToolUse', f'{DISPATCH}.{PATH}'),
        'prompt-is-no-text': create_dispatch('PreToolUse', ['Do the task']),
        'quoted': create_dispatch('PreToolUse', f'It was told: "{DISPATCH}{PATH}. Go."'),
        'quoted-after-other-words': create_dispatch(
            'PreToolUse', f'It was told: "You build one task. {DISPATCH}{PATH}. Go."'
        ),
        'in-a-markdown-quote': create_dispatch('PreToolUse', f'Its order:\n\n> {DISPATCH}{PATH}.'),
        'in-a-code-block': create_dispatch(
            'PreToolUse', f'Its order:\n\n```text\n{DISPATCH}{PATH}.\n```\n\nCheck it.'
        ),
        'to-an-agent-that-never-builds': create_dispatch(
            'PreToolUse', f'{DISPATCH}{PATH}', agent='red-thread:devils-advocate'
        ),
        'by-an-agent': {**by_an_agent, 'agent_id': 'a9'},
        'another-event': create_dispatch('Notification', f'{DISPATCH}{PATH}'),
        'unknown-agent': create_turn('SubagentStop', Path()),
    }
    return pytest.mark.parametrize('payload', as_labelled_params(dispatches))


def wired_event_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('event', [pytest.param(event, id=event) for event in WIRED])


def unreadable_input_cases() -> pytest.MarkDecorator:
    texts = {'empty': '', 'not-json': 'no', 'a-list': '[1]', 'input-is-text': '{"tool_input": "a"}'}
    return pytest.mark.parametrize('text', as_labelled_params(texts))


def unreadable_line_cases() -> pytest.MarkDecorator:
    lines = {'nested-deeply': '[' * 200_000, 'a-long-number': '9' * 5_000, 'no-json': '{'}
    return pytest.mark.parametrize('line', as_labelled_params(lines))


@pytest.fixture
def tree(tmp_path: Path) -> BriefedTree:
    repository = create_empty_repository(tmp_path.joinpath('my project'))
    repository.write('a.txt', 'a')
    repository.commit('start')
    return BriefedTree(repository=repository)


@pytest.fixture
def brief(tree: BriefedTree) -> Path:
    return tree.write_brief()


@pytest.fixture
def progress_hook(repository_root: Path, tree: BriefedTree) -> ProgressHook:
    return ProgressHook(root=repository_root, project=tree.root)


class TestProgressHook:
    @course_cases()
    def test_the_course_of_a_brief_is_logged_beside_it(
        self, progress_hook: ProgressHook, tree: BriefedTree, brief: Path, course: Course
    ) -> None:
        progress_hook.send(*(fill(payload, brief) for payload in course.payloads))

        assert tree.list_events() == list(course.events)

    def test_a_line_holds_the_time_the_task_and_the_agent(
        self, progress_hook: ProgressHook, tree: BriefedTree, brief: Path
    ) -> None:
        progress_hook.send(create_dispatch('PreToolUse', write_prompt(brief)))

        (event,) = tree.read()
        assert (event.task, event.agent) == ('T1', CODER)
        assert timedelta() <= datetime.now(UTC) - event.at < WAITING

    @worded_prompt_cases()
    def test_the_dispatch_is_found_wherever_the_prompt_says_it(
        self, progress_hook: ProgressHook, tree: BriefedTree, brief: Path, prompt: str
    ) -> None:
        progress_hook.send(fill(create_dispatch('PreToolUse', prompt), brief))

        assert tree.list_events() == ['handed_out']

    def test_the_dispatch_that_kick_off_prescribes_is_logged(
        self, progress_hook: ProgressHook, tree: BriefedTree, brief: Path, repository_root: Path
    ) -> None:
        lines = repository_root.joinpath(DISPATCH_FILE).read_text(encoding='utf-8').splitlines()
        prescribed = next(line.strip() for line in lines if line.strip().startswith(DISPATCH))
        written = prescribed.removeprefix(DISPATCH).partition('. ')[0]

        prompt = prescribed.replace(written, str(brief))
        progress_hook.send(create_dispatch('PreToolUse', prompt))

        assert Path(written).is_absolute()
        assert tree.list_events() == ['handed_out']

    @other_dispatch_cases()
    def test_anything_else_is_left_out(
        self, progress_hook: ProgressHook, tree: BriefedTree, brief: Path, payload: Payload
    ) -> None:
        progress_hook.send(fill(payload, brief))

        assert not tree.log.exists()

    @unreadable_input_cases()
    def test_input_the_hook_cannot_read_is_passed_over(
        self, progress_hook: ProgressHook, text: str
    ) -> None:
        finished = progress_hook.send_text(text)

        assert (finished.code, finished.out, finished.err) == (0, '', '')


class TestOtherWorktrees:
    @pytest.fixture
    def elsewhere(self, tree: BriefedTree, tmp_path: Path) -> BriefedTree:
        root = tmp_path.joinpath('queue')
        tree.repository.run('worktree', 'add', '--quiet', '-b', 'queue', str(root))
        return BriefedTree(repository=GitRepository(root=root))

    def test_an_agent_is_found_in_the_log_of_the_worktree_its_brief_is_in(
        self, progress_hook: ProgressHook, tree: BriefedTree, elsewhere: BriefedTree
    ) -> None:
        prompt = write_prompt(elsewhere.write_brief('T2'))
        progress_hook.send(
            create_dispatch('PreToolUse', prompt),
            create_dispatch('PostToolUse', prompt, 'async_launched'),
            create_turn('SubagentStop', tree.root),
        )

        assert [(event.event, event.task) for event in elsewhere.read()] == [
            ('handed_out', 'T2'),
            ('launched', 'T2'),
            ('returned', 'T2'),
        ]
        assert not tree.log.exists()

    def test_a_directory_outside_git_knows_no_agent(
        self, repository_root: Path, tmp_path: Path
    ) -> None:
        hook = ProgressHook(root=repository_root, project=tmp_path)

        hook.send(create_turn('SubagentStop', tmp_path))

        assert list(tmp_path.iterdir()) == []


class TestLogThatCannotBeWritten:
    def test_a_link_in_place_of_the_log_is_not_followed(
        self, progress_hook: ProgressHook, tree: BriefedTree, brief: Path, tmp_path: Path
    ) -> None:
        target = tmp_path.joinpath('target.txt')
        target.write_text('kept', encoding='utf-8')
        tree.log.symlink_to(target)

        progress_hook.send(create_dispatch('PreToolUse', write_prompt(brief)))

        assert target.read_text(encoding='utf-8') == 'kept'

    def test_a_directory_in_place_of_the_log_stops_nothing(
        self, progress_hook: ProgressHook, tree: BriefedTree, brief: Path
    ) -> None:
        tree.log.mkdir()

        progress_hook.send(
            create_dispatch('PreToolUse', write_prompt(brief)),
            create_turn('SubagentStop', tree.root, AGENT_ID),
        )

        assert list(tree.log.iterdir()) == []


class TestDamagedLogs:
    @pytest.fixture
    def launched(self, brief: Path) -> Payload:
        return create_dispatch('PostToolUse', write_prompt(brief), 'async_launched')

    def test_a_line_cut_short_costs_no_later_event(
        self, progress_hook: ProgressHook, tree: BriefedTree, launched: Payload
    ) -> None:
        tree.log.write_text('{"at": "2026-12-01T09', encoding='utf-8')

        progress_hook.send(launched, create_turn('SubagentStop', tree.root))

        cut, *lines = tree.log.read_text(encoding='utf-8').splitlines()
        assert cut == '{"at": "2026-12-01T09'
        assert [decode_json(line, dict[str, str])['event'] for line in lines] == [
            'launched',
            'returned',
        ]

    @unreadable_line_cases()
    def test_a_line_that_json_refuses_hides_no_other(
        self, progress_hook: ProgressHook, tree: BriefedTree, launched: Payload, line: str
    ) -> None:
        tree.log.write_text(f'{line}\n', encoding='utf-8')

        progress_hook.send(launched, create_turn('SubagentStop', tree.root))

        _, *lines = tree.log.read_text(encoding='utf-8').splitlines()
        events = [decode_json(line, dict[str, str])['event'] for line in lines]
        assert events == ['launched', 'returned']

    def test_logs_that_cannot_be_read_hide_no_other(
        self, progress_hook: ProgressHook, tree: BriefedTree, launched: Payload
    ) -> None:
        briefs = tree.log.parent.parent
        for name in ('20200101-before', '20990101-after'):
            briefs.joinpath(name, EVENT_FILE).mkdir(parents=True)

        progress_hook.send(launched, create_turn('SubagentStop', tree.root))

        assert tree.list_events() == ['launched', 'returned']


class TestProgressWiring:
    def test_the_hook_runs_around_the_agent_tool_and_at_each_turn_of_an_agent(
        self, progress_hook: ProgressHook
    ) -> None:
        assert progress_hook.wiring.find_matchers(progress_hook.script) == WIRED

    def test_the_wired_command_logs_a_dispatch(
        self, progress_hook: ProgressHook, tree: BriefedTree, brief: Path
    ) -> None:
        payload = create_dispatch('PreToolUse', write_prompt(brief))

        finished = progress_hook.send_as_wired('PreToolUse', payload)

        assert (finished.code, finished.out) == (0, '')
        assert tree.list_events() == ['handed_out']

    def test_an_older_python_the_owner_chose_for_uv_is_used_for_no_event(
        self, progress_hook: ProgressHook, tree: BriefedTree, brief: Path
    ) -> None:
        prompt = write_prompt(brief)
        payloads = {
            'PreToolUse': create_dispatch('PreToolUse', prompt),
            'PostToolUse': create_dispatch('PostToolUse', prompt, 'async_launched'),
            'SubagentStop': create_turn('SubagentStop', tree.root),
            'SubagentStart': create_turn('SubagentStart', tree.root),
            'PostToolUseFailure': create_dispatch('PostToolUseFailure', prompt),
        }

        for event, payload in payloads.items():
            progress_hook.send_as_wired(event, payload, UV_PYTHON='3.12')

        assert payloads.keys() == WIRED.keys()
        assert tree.list_events() == ['handed_out', 'launched', 'returned', 'resumed', 'failed']

    @wired_event_cases()
    def test_no_event_waits_for_a_download_of_python(
        self, progress_hook: ProgressHook, event: str
    ) -> None:
        command = progress_hook.wiring.find_command(event, progress_hook.script)

        assert '--no-python-downloads' in ' '.join(command)

    @wired_event_cases()
    def test_without_uv_nothing_is_held_up(
        self, progress_hook: ProgressHook, programs: Path, event: str
    ) -> None:
        finished = progress_hook.send_as_wired(event, {}, PATH=str(programs))

        assert (finished.code, finished.out) == (0, '')

    @wired_event_cases()
    def test_without_a_python_for_uv_nothing_is_held_up(
        self, progress_hook: ProgressHook, failing_uv: Path, event: str
    ) -> None:
        finished = progress_hook.send_as_wired(event, {}, PATH=str(failing_uv))

        assert (finished.code, finished.out) == (0, '')
