"""A stand-in for gh: the issue, pull request and api commands red-thread uses, over one file."""

import json
import re
import sys
from argparse import ArgumentParser
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import unquote

if TYPE_CHECKING:
    from argparse import Namespace
    from collections.abc import Callable, Sequence

HOME = 'https://github.com/example/project'
HEADS = 'refs/heads/'
BRANCHES = 'repos/{owner}/{repo}/git/matching-refs/heads/'
COMPARISON = re.compile(r'repos/\{owner\}/\{repo\}/compare/(?P<base>[^/]+?)\.\.\.(?P<branch>[^/]+)')

type Issue = dict[str, Any]
type Hub = dict[str, Any]


@dataclass(slots=True, kw_only=True, frozen=True)
class Command:
    path: tuple[str, str]
    act: Callable[[Hub, Namespace], str]
    takes_url: bool = False
    required: tuple[str, ...] = ()
    optional: tuple[str, ...] = ()


class UnknownIssueError(Exception):
    def __init__(self, *, url: str) -> None:
        self.url = url
        super().__init__(f'GraphQL: Could not resolve to an issue or pull request: {url}')


class UnknownPathError(Exception):
    def __init__(self, *, path: str) -> None:
        self.path = path
        super().__init__(f'gh: Not Found (HTTP 404): {path}')


def split_urls(value: str | None) -> list[str]:
    return [] if value is None else value.split(',')


def find_issue(hub: Hub, name: str) -> Issue:
    url = f'{HOME}/issues/{name}' if name.isdecimal() else name
    if url not in hub['issues']:
        raise UnknownIssueError(url=url)
    return hub['issues'][url]


def read_body(path: str) -> str:
    return Path(path).read_text(encoding='utf-8').replace('\n', '\r\n')


def create_issue(hub: Hub, arguments: Namespace) -> str:
    url = f'{HOME}/issues/{len(hub["issues"]) + 1}'
    linked = [arguments.parent] if arguments.parent else []
    blocked_by = split_urls(arguments.blocked_by)
    for other in (*linked, *blocked_by):
        find_issue(hub, other)
    hub['issues'][url] = {
        'url': url,
        'title': arguments.title,
        'body': read_body(arguments.body_file),
        'state': 'OPEN',
        'parent': arguments.parent,
        'blockedBy': blocked_by,
        'closing': None,
    }
    return url


def edit_issue(hub: Hub, arguments: Namespace) -> str:
    issue = find_issue(hub, arguments.url)
    removed = split_urls(arguments.remove_blocked_by)
    kept = [url for url in issue['blockedBy'] if url not in removed]
    issue['title'] = arguments.title or issue['title']
    issue['parent'] = arguments.parent or issue['parent']
    issue['blockedBy'] = [*kept, *split_urls(arguments.add_blocked_by)]
    if arguments.body_file:
        issue['body'] = read_body(arguments.body_file)
    return arguments.url


def close_issue(hub: Hub, arguments: Namespace) -> str:
    issue = find_issue(hub, arguments.url)
    issue['state'] = 'CLOSED'
    issue['closing'] = {'reason': arguments.reason, 'comment': arguments.comment}
    return ''


def view_issue(hub: Hub, arguments: Namespace) -> str:
    issue = find_issue(hub, arguments.url)
    parent = {'url': issue['parent'], 'state': 'OPEN'} if issue['parent'] else None
    blockers = [{'url': url, 'state': 'OPEN'} for url in issue['blockedBy']]
    shown = {
        **issue,
        'parent': parent,
        'blockedBy': {'nodes': blockers, 'totalCount': len(blockers)},
    }
    return json.dumps({name: shown[name] for name in arguments.json.split(',')})


def list_pulls(hub: Hub, arguments: Namespace) -> str:
    pulls = [pull for pull in hub['pulls'] if pull['headRefName'] == arguments.head]
    names = arguments.json.split(',')
    return json.dumps([{name: pull[name] for name in names} for pull in pulls])


def view_repository(hub: Hub, arguments: Namespace) -> str:
    return json.dumps({name: hub[name] for name in arguments.json.split(',')})


def show_commit(commit: dict[str, str]) -> dict[str, object]:
    author = {'name': 'Someone', 'date': commit['date']}
    return {'sha': commit['sha'], 'commit': {'message': commit['message'], 'author': author}}


def compare_branches(hub: Hub, path: str) -> dict[str, object]:
    compared = COMPARISON.fullmatch(path)
    branch = '' if compared is None else unquote(compared['branch'])
    if branch not in hub['branches']:
        raise UnknownPathError(path=path)
    return {'status': 'ahead', 'commits': list(map(show_commit, hub['branches'][branch]))}


def request(hub: Hub, path: str) -> str:
    if path == BRANCHES:
        return json.dumps([{'ref': f'{HEADS}{name}', 'object': {}} for name in hub['branches']])
    return json.dumps(compare_branches(hub, path))


def run_command(hub: Hub, group: str, verb: str, rest: Sequence[str]) -> str:
    command = next(command for command in COMMANDS if command.path == (group, verb))
    return command.act(hub, create_parser(command).parse_args(rest))


COMMANDS = (
    Command(
        path=('issue', 'create'),
        act=create_issue,
        required=('title', 'body-file'),
        optional=('parent', 'blocked-by'),
    ),
    Command(
        path=('issue', 'edit'),
        act=edit_issue,
        takes_url=True,
        optional=('title', 'body-file', 'parent', 'add-blocked-by', 'remove-blocked-by'),
    ),
    Command(
        path=('issue', 'close'),
        act=close_issue,
        takes_url=True,
        required=('reason',),
        optional=('comment',),
    ),
    Command(path=('issue', 'view'), act=view_issue, takes_url=True, required=('json',)),
    Command(path=('pr', 'list'), act=list_pulls, required=('state', 'head', 'json')),
    Command(path=('repo', 'view'), act=view_repository, required=('json',)),
)


def create_parser(command: Command) -> ArgumentParser:
    parser = ArgumentParser(prog=' '.join(('gh', *command.path)), allow_abbrev=False)
    if command.takes_url:
        parser.add_argument('url')
    for name in (*command.required, *command.optional):
        parser.add_argument(f'--{name}', required=name in command.required)
    return parser


def main(argv: Sequence[str]) -> int:
    state, group, verb, *rest = argv
    path = Path(state)
    hub = json.loads(path.read_text(encoding='utf-8'))
    try:
        answer = request(hub, verb) if group == 'api' else run_command(hub, group, verb, rest)
    except (UnknownIssueError, UnknownPathError) as error:
        print(error, file=sys.stderr)
        return 1
    path.write_text(json.dumps(hub), encoding='utf-8')
    print(answer)
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
