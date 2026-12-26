"""The detectors for a value that a secret-like name gives away."""

import re

from detect_secrets.plugins.keyword import DENYLIST

from red_thread_core.redaction.detectors import MIXED, Detector
from red_thread_core.redaction.syntax import CALL_START, CODE, REFERENCE, STATEMENT, SURE_TYPE, TYPE

KEYWORD_LABEL = 'secret-keyword'
HINT = re.compile(r'(?i)contrase|key|pass|pwd|secret|token')

NAME = r'(?i:token|secret|password|passwd|api_?key)\w{0,60}'
SERVICE = (
    r'(?:ADMIN|AMQP|AUTH|DATABASE|DB|DOCKER|EMAIL|FTP|HTTP|JENKINS|KEYSTORE|LDAP|LOGIN|MAIL'
    r'|MARIADB|MONGO|MQTT|MYSQL|NEXUS|PG|POSTGRES|PROXY|RABBITMQ(?:_DEFAULT)?|REDIS|ROOT|SERVICE|SMTP|SSH'
    r'|SUDO|USER|VPN)'
)
SERVICE_PASS = rf'(?:{SERVICE}_|DB)PASS'
LAST_NAME = rf'(?i:token|secret|password|passwd|pwd|(?:api|secret)[_-]?key|{SERVICE_PASS})'
LIBRARY_WORD = rf'(?i:{"|".join(DENYLIST)})'
LIBRARY_NAME = rf'{LIBRARY_WORD}\w{{0,60}}'
SHORT_NAME = rf'(?i:pwd|{SERVICE_PASS})'
KEY_NAME = r'(?i:api-key|(?:access|account|auth|encryption|master|private|shared|signing)[_-]?key)'

CLOSE = r'\\?["\']?[ \t]*+'
SET_TO = r'(?:[ \t]*+[:=][ \t]*+\\?["\']?|\\?["\'][ \t]*+[:=][ \t]*+\\?["\'])'
PREFIX = r'(?:[bBrRuU@]{1,2}(?=["\']))?'
QUOTE = r'(?:(?P<slash>\\)|(?<!\\))(?P<quote>["\'`])'
UNQUOTE = r'(?(slash)\\)(?P=quote)'
APOSTROPHE = r'(?<=[A-Za-z])\'(?=[A-Za-z])'
WORDS = (
    r'(?(slash)(?![\\"\'])[^\n]'
    rf'|(?:\\[^\n]|(?!(?P=quote))(?:[^\n\\"\']|{APOSTROPHE})))'
)
SOLID = r'(?(slash)(?!\\?(?P=quote))\S|(?:\\\S|(?!(?P=quote))[^\s\\]))'
WHOLE_STRING = (
    rf'{QUOTE}(?!{REFERENCE}|[^\n`]{{0,200}}\$\{{)(?P<secret>{WORDS}{{6,}}|{SOLID}{{6,}}){UNQUOTE}'
)
RANDOM_STRING = (
    r'["\'`](?P<secret>(?=[A-Za-z+/=]*\d[A-Za-z+/=]*\d)(?=[\d+/=]*[A-Za-z])[A-Za-z0-9+/=]{12,})'
    r'["\'`]'
)

NOT_A_NUMBER = r'(?!\d+(?:[\s,;"\')\]}]|$))'
WORD = r'(?:[^\s,;"\'\\]|\\(?!["\']))'
LONE_WORD = rf'(?!{CODE}|[/~.$<{{#*-]){MIXED}[^\s"\'`,;]{{7,}}[^\s"\'`,;:]'
WORD_END = r'(?=\s|$|(?<![(\[])\\?["\']|[,;][A-Z])'
NAMED_PART = r'(?:\d{4}|[A-Za-z]*+\d{0,3})'
NAMED_PARTS = rf'(?:{NAMED_PART}[-_./:]){{0,20}}{NAMED_PART}(?![\w+/=-])'
SNAKE_CASE = r'(?<!["\'])[a-z][a-z0-9]*(?:_[a-z0-9]+)+(?![\w+/=-])'
PLACE = rf'(?:[/~.$<{{%*\\]|[A-Za-z]:[\\/]|(?=[^\s/"\']{{1,60}}/){NAMED_PARTS})'
PASS_WORD = rf'{MIXED}{WORD}{{6,}}'
KEY_WORD = (
    rf'(?!{CODE}|[/~.$]|{NAMED_PARTS}|{SNAKE_CASE}){MIXED}(?=\D*\d+[A-Za-z+/=_-]+\d)[\w+/=-]{{12,}}'
)

WRAPPER = (
    r'(?:(?:[\w.]{0,40}Secret(?:Str|Bytes|String)|Some|String::from|Buffer\.from|[Ss]tr|[Bb]ytes'
    r'|Field)\([ \t]*|[\w.]{1,60}\((?:[^()"\'\n]{0,80}[ ,])?default[ ]?=[ ]?)'
)

ASSIGNMENTS = Detector(
    label=KEYWORD_LABEL,
    hint=HINT,
    patterns=(
        re.compile(
            rf'{NAME}{CLOSE}(?::[ \t]*+(?!{SURE_TYPE}|{STATEMENT}|{CODE})|=[ \t]*+(?!{CODE})'
            rf'|[:=][ \t]*+\\?["\'](?!{REFERENCE}))(?P<secret>{NOT_A_NUMBER}{WORD}{{6,}})'
        ),
        re.compile(
            rf'{NAME}\??[ \t]*:[ \t]*(?:{TYPE}[ \t]*)?=[ \t]*{WRAPPER}{{0,3}}{PREFIX}{WHOLE_STRING}'
        ),
        re.compile(rf'{NAME}{CLOSE}[:=][ \t]*{WRAPPER}{{1,3}}{PREFIX}{WHOLE_STRING}'),
        re.compile(
            rf'{NAME}(?:[ \t]+(?:\*?string|\[\]byte)[ \t]*=|[ \t]*:=|[ \t]*=(?=[ \t]*[bBuU@]["\']))'
            rf'[ \t]*{PREFIX}(?=["\'`]{MIXED}){WHOLE_STRING}'
        ),
        re.compile(
            rf'{NAME}[ \t]*(?::[ \t]*{TYPE}[ \t]*)?:?=[ \t]*{CALL_START}'
            rf'[^"\'`\n]{{0,60}}{RANDOM_STRING}'
        ),
        re.compile(
            r'://[^/\s:@]{1,256}:[^@\s]{1,512}@'
            rf'|{SHORT_NAME}{SET_TO}(?!{CODE}|{PLACE})(?P<secret>{PASS_WORD})'
        ),
        re.compile(
            rf'(?:TOKEN|SECRET|PASSWORD|PASSWD|API_?KEY)[A-Z0-9_]{{0,60}}=(?!{REFERENCE})'
            rf'(?P<secret>{NOT_A_NUMBER}{WORD}{{6,}}+{WORD_END})'
        ),
        re.compile(
            rf'(?:PWD|{SERVICE_PASS})=(?!{REFERENCE}|{PLACE})(?P<secret>{PASS_WORD}+{WORD_END})'
        ),
        re.compile(rf'{KEY_NAME}{SET_TO}(?P<secret>{KEY_WORD})'),
    ),
)

LIBRARY_STRING = rf'{QUOTE}(?!{REFERENCE})(?P<secret>(?=\w)(?:{WORDS}+|{SOLID}+)){UNQUOTE}'

LIBRARY_ASSIGNMENTS = Detector(
    label=KEYWORD_LABEL,
    hint=HINT,
    patterns=(
        re.compile(
            rf'{LIBRARY_NAME}[]\'"]{{0,2}}[ \t]*+(?:={{1,3}}>?|!={{1,2}}|:)[ \t]*+{LIBRARY_STRING}'
        ),
        re.compile(rf'{LIBRARY_STRING}[ \t]*+[!=]{{2,3}}[ \t]*+\w{{0,60}}{LIBRARY_WORD}'),
        re.compile(rf'{LIBRARY_WORD}\S{{0,80}}?[ \t]*+{LIBRARY_STRING};'),
    ),
)

NEXT_LINES = Detector(
    label=KEYWORD_LABEL,
    hint=HINT,
    patterns=(
        re.compile(
            rf'(?m){LAST_NAME}["\']?[ \t]*+:[ \t]*+(?:[|>][+-]?\d?)?[ \t]*+\r?\n'
            rf'(?P<indent>[ \t]*+)["\']?(?P<secret>{LONE_WORD}(?:\r?\n(?P=indent){LONE_WORD}'
            r'(?=[ \t]*\r?$))*)["\']?,?[ \t]*\r?$'
        ),
        re.compile(
            rf'\bname["\']?[ \t]*[:=][ \t]*["\']?\w{{0,60}}{LAST_NAME}["\']?[ \t]*,?\s{{0,200}}'
            rf'["\']?value["\']?[ \t]*[:=][ \t]*["\']?(?P<secret>{LONE_WORD})'
        ),
        re.compile(
            rf'\bvariable[ \t]+"\w{{0,60}}{LAST_NAME}"[ \t]*\{{'
            r'(?:(?!\n\}|\bvariable\b)[^"]|"[^"\n]{0,200}"){0,400}?'
            rf'\bdefault[ \t]*=[ \t]*"(?P<secret>{MIXED}[^"\s]{{6,400}})"'
        ),
    ),
)
