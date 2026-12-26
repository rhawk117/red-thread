"""The detector for a literal behind a call or a reference, the fallback of a secret-like name."""

import re

from red_thread_core.redaction.assignments import (
    CLOSE,
    HINT,
    KEYWORD_LABEL,
    LAST_NAME,
    PLACE,
    PREFIX,
    RANDOM_STRING,
    WHOLE_STRING,
)
from red_thread_core.redaction.detectors import MIXED, Detector
from red_thread_core.redaction.syntax import ARGUMENTS, IDENT, REFERENCE, STRING, TYPE

NAME = rf'{LAST_NAME}(?i:_(?:default|dev|local|prod|production|staging|test))?'
TYPED = rf'{CLOSE}\??:[ \t]*{TYPE}[ \t]*=[ \t]*'
SET_TO = rf'(?:{TYPED}|{CLOSE}(?::=|=>|[:=])[ \t]*)'
BEFORE = r'(?:(?:await|new)[ ]|[\w.]{1,40}\(){0,2}'

STEP = rf'(?:(?:\??\.|::|->)(?:{IDENT})?|\[[^\]\n]{{1,80}}\]|\({ARGUMENTS}\)|!(?!=))'
OPERAND = rf'[!&*]?{IDENT}{STEP}{{0,16}}'
ARGUMENTS_BEFORE = rf'(?:[^()"\']|{STRING}|\({ARGUMENTS}\)){{0,150}}?'
DEFAULT = r'\b(?:default(?:_?[vV]alue)?|fallback)[ ]?[:=][ ]?'
LOOKUP = (
    r'(?i:config|env|environ|fetch|get|get_?attr|get_?(?:or_?)?(?:default|else)|lookup|option|pop'
    r'|get_?(?:config|env|param|property|setting|str|string|value|var)|param|property|setting|str)'
)

ALGORITHM = (
    r'(?i:(?:aes|argon|base|blake|ecdsa|ed|es|hs|md|oauth|pbkdf|ps|rs|rsa|sha|utf)[-_]?\d{1,5}'
    r'[a-z]{0,2}(?:[-_/.:]\w{1,20}){0,4})(?!\w)'
)
VALUE = (
    r'(?P<fence>["\'`])'
    rf'(?P<secret>(?!{REFERENCE}|{ALGORITHM}|{PLACE}|\w{{1,20}}://){MIXED}[^\s"\'`]{{6,400}})(?P=fence)'
)

OR_ELSE = r'\.(?i:(?:get_?)?or_?(?:else|default)(?:_?get)?|unwrap_or(?:_else)?)\((?:\|\w*\|[ ]?)?'
OTHERWISE = (
    rf'(?:\s{{0,40}}(?:\|\||\?\?|\?:)\s{{0,40}}|\s{{1,40}}or\s{{1,40}}|[ ]?\|[ ]?default\([ ]?'
    rf'|\s{{1,40}}if[ ](?:[^\n"\'`:;]|{STRING}){{1,80}}?[ ]else[ ]'
    rf'|\s{{0,40}}\?[ ]?{OPERAND}\s{{0,40}}:[ ]?|{OR_ELSE})'
)
EARLIER = rf'(?:{OPERAND}{OTHERWISE}){{0,3}}'

FALLBACKS = Detector(
    label=KEYWORD_LABEL,
    hint=HINT,
    patterns=(
        re.compile(
            rf'{NAME}{TYPED}[\w.]{{1,60}}\({ARGUMENTS_BEFORE}{DEFAULT}{PREFIX}{WHOLE_STRING}'
        ),
        re.compile(
            rf'{NAME}{SET_TO}{EARLIER}{BEFORE}{OPERAND}\({ARGUMENTS_BEFORE}{DEFAULT}{PREFIX}{VALUE}'
        ),
        re.compile(
            rf'{NAME}{SET_TO}{EARLIER}{BEFORE}(?:{IDENT}{STEP}{{0,16}}(?:\.|::|->))?{LOOKUP}'
            rf'\({ARGUMENTS_BEFORE},\s{{0,40}}{PREFIX}{VALUE}\s{{0,40}}[,)]'
        ),
        re.compile(
            rf'{NAME}{SET_TO}{EARLIER}{BEFORE}{OPERAND}\({ARGUMENTS_BEFORE},\s{{0,40}}{PREFIX}{RANDOM_STRING}'
        ),
        re.compile(
            rf'{NAME}{SET_TO}["\']?(?:\$?\{{\{{[ ]?|\()?{OPERAND}{OTHERWISE}'
            rf'{EARLIER}{PREFIX}{VALUE}'
        ),
    ),
)
