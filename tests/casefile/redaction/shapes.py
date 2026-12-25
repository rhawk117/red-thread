"""Lines a secret is written in, lines that only look like one, and text that is slow to scan."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from tests.params import as_labelled_params, as_params

if TYPE_CHECKING:
    import pytest
    from _pytest.mark import ParameterSet

VALUE = 'VALUE'
WORD = 'WORD'
KEYWORD = 'secret-keyword'
CREDENTIALS = 'basic-auth-credentials'
HEADER = 'authorization-header'


@dataclass(slots=True, kw_only=True, frozen=True)
class LeakShape:
    name: str
    template: str
    label: str = KEYWORD
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def scrubbed(self) -> str:
        return self.write(f'[REDACTED:{self.label}]')

    def write(self, value: str) -> str:
        return self.template.replace(VALUE, value)


TYPED_DEFAULTS = (
    LeakShape(name='pydantic', template='password: SecretStr = SecretStr("VALUE")'),
    LeakShape(name='untyped-wrapper', template='password = SecretStr("VALUE")'),
    LeakShape(name='field-default', template='password: str = Field(default="VALUE")'),
    LeakShape(name='bytes', template='password: bytes = b"VALUE"'),
    LeakShape(name='go-const', template='const apiKey string = "VALUE"'),
    LeakShape(name='go-var', template='var password string = "VALUE"'),
    LeakShape(name='go-short', template='password := "VALUE"'),
    LeakShape(name='rust', template='const API_KEY: &\'static str = "VALUE";'),
    LeakShape(name='typescript', template='const token: string = `VALUE`;'),
    LeakShape(name='literal-in-a-call', template='token = decode("VALUE")'),
)
COMMANDS = (
    LeakShape(name='header', template='curl -H "X-Api-Key: VALUE" https://x.io'),
    LeakShape(name='yaml-key', template='api-key: VALUE'),
    LeakShape(name='flag', template='--api-key=VALUE'),
    LeakShape(name='query', template='https://x.io/?api-key=VALUE'),
    LeakShape(name='escaped-json', template=r'curl -d "{\"password\":\"VALUE\"}"'),
    LeakShape(name='curl-user', template='curl -u admin:VALUE https://x.io', label=CREDENTIALS),
    LeakShape(name='basic', template='Authorization: Basic VALUE', label=HEADER),
    LeakShape(name='token', template='Authorization: Token VALUE', label=HEADER),
    LeakShape(name='bearer', template='Authorization: bearer VALUE', label=HEADER),
)
ADDRESSES = (
    LeakShape(name='no-user', template='redis://:VALUE@cache:6379/0', label=CREDENTIALS),
    LeakShape(name='at-in-user', template='postgres://app@corp:VALUE@db:5432/x', label=CREDENTIALS),
)
SETTINGS = (
    LeakShape(name='pass', template='DB_PASS=VALUE'),
    LeakShape(name='pwd', template='MYSQL_PWD=VALUE'),
    LeakShape(name='connection-string', template='Server=db;Uid=sa;Pwd=VALUE;'),
    LeakShape(name='shared-access-key', template='SharedAccessKeyName=Root;SharedAccessKey=VALUE'),
    LeakShape(name='encryption-key', template='ENCRYPTION_KEY=VALUE'),
    LeakShape(name='kubernetes', template='- name: DB_PASSWORD\n  value: VALUE'),
    LeakShape(name='json-pair', template='{"name": "DB_PASSWORD", "value": "VALUE"}'),
    LeakShape(name='block-scalar', template='password: |\n  VALUE'),
    LeakShape(name='next-line', template='password:\n  VALUE\nuser: app'),
    LeakShape(
        name='terraform',
        template='variable "db_password" {\n  type = string\n  default = "VALUE"\n}',
    ),
)

ORDINARY_LINES = {
    'python-if': 'if token: mode = "WORD"',
    'javascript-else-if': 'else if token: kind = "WORD"',
    'prose-with-an-assignment': 'token: the header is checked when ENV = "WORD"',
    'link': 'Token: see <a href="https://x.io/docs/WORD">docs</a>',
    'table-row': '| token: | default = "WORD" |',
    'generic-type': 'The signature is def count(tokens: list[WORD]) -> int',
    'optional-type': 'max_tokens: Optional[WORD]',
    'type': 'password: SecretStr',
    'union': 'password: string | undefined',
    'call': 'token = request.WORD.get("X-Token")',
    'plain-call': 'password = WORD(prompt)',
    'dotted-name': 'PASSWORD_MIN_LENGTH = settings.WORD',
    'item': 'token = request.WORD["X-Token"]',
    'shell-variable': 'DB_PASS=$DB_PASS mysql --user=WORD',
    'expression': 'password: ${{ secrets.WORD }}',
    'placeholder': 'api_key: <your WORD key>',
    'curl-variables': 'curl -u "$WORD:$PASSWORD" https://x.io',
    'words-after-basic': 'Authorization: Basic WORD',
    'ssh-address': 'git+ssh://git@WORD:22/org/repo@v1',
    'port-and-path': 'http://:8080/WORD@v1',
    'key-type': 'private_key: Ed25519PrivateKey | WORD',
    'key-algorithm': 'signing_key: ecdsa-p256-sha256',
    'key-path': 'private_key: certs/WORD/server1.pem',
    'block-under-an-if': 'if token:\n    return WORD',
    'kubernetes-word': '- name: LOG_TOKEN\n  value: WORD',
    'working-directory': 'PWD=/home/WORD/x1',
}
HOSTILE_UNITS = {
    'typed-name': 'token: x ',
    'name': 'password',
    'name-and-spaces': 'token' + ' ' * 400,
    'open-string': 'password="',
    'key-row': 'MIIEowIBAAKCAQEAx3f9\n',
    'key-row-on-one-line': r'MIIEowIBAAKCAQEAx3f9\n',
    'key-begin': '-----BEGIN PRIVATE KEY-----\n',
    'backtick': '`a',
    'comment': '//',
    'web-token': 'eyJ',
    'openai': 'sk-',
    'address': '://a:',
    'curl': 'curl -u ',
    'nested-type': 'token: A[[',
}


def typed_default_params() -> list[ParameterSet]:
    return as_params(TYPED_DEFAULTS)


def leak_shape_params() -> list[ParameterSet]:
    return as_params((*COMMANDS, *ADDRESSES, *SETTINGS))


def ordinary_line_params() -> list[ParameterSet]:
    return as_labelled_params(ORDINARY_LINES)


def hostile_unit_params() -> list[ParameterSet]:
    return as_labelled_params(HOSTILE_UNITS)
