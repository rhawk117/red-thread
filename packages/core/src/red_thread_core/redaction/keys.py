"""A private key in every state it is found in: whole, cut off at either end, or half replaced."""

import re

from red_thread_core.redaction.detectors import Detector

KEY_LABEL = 'private-key'
KEY_MARKER = rf'\[REDACTED:{KEY_LABEL}\]'
KEY_NAME = r'[A-Z0-9 ]{0,40}PRIVATE KEY(?: BLOCK)?-----'
KEY_BEGIN = rf'-----BEGIN {KEY_NAME}'
KEY_END = rf'-----END {KEY_NAME}'

BREAK = r'[ \t]*+(?:\r?\n|\\r\\n|\\n)[ \t>]*+'
HEADER = r'(?:Proc-Type|DEK-Info|Version|Comment|Hash|Charset|MessageID):[^\r\n\\]{0,200}'
ROW_END = r'(?=[ \t]*(?:$|\r?\n|\\[rn]|["\'`]))'
DOTS = r'(?:\.{3,}|\N{HORIZONTAL ELLIPSIS})'
CUT_ROW = rf'(?=[A-Za-z0-9+/=]{{8}})[A-Za-z0-9+/=]++[ \t]*+{DOTS}[A-Za-z0-9+/=]*+'
ROW = rf'(?:{CUT_ROW}|[A-Za-z0-9+/=]++{ROW_END})'
LONG_ROW = rf'(?=[A-Za-z0-9+/=]{{16}}){ROW}'

MORE_ROWS = rf'(?:{BREAK}{ROW})*+'
MORE_PARTS = rf'(?:(?:{BREAK})++(?:{DOTS}(?:{BREAK})++)?{LONG_ROW}{MORE_ROWS})*+'
ROWS_ABOVE = rf'(?:{HEADER}(?:{BREAK})++|{LONG_ROW}(?:{BREAK})++|{ROW}{BREAK})++'

PRIVATE_KEYS = Detector(
    label=KEY_LABEL,
    patterns=(
        re.compile(rf'{KEY_BEGIN}(?:[^-]++|-(?!----(?:BEGIN|END) {KEY_NAME}))*+{KEY_END}'),
        re.compile(rf'{KEY_BEGIN}(?:(?:{BREAK})++{HEADER})*+{MORE_ROWS}{MORE_PARTS}'),
        re.compile(
            rf'{KEY_MARKER}(?:{BREAK})++'
            rf'(?P<secret>(?:{HEADER}(?:{BREAK})++)*+{LONG_ROW}{MORE_ROWS}{MORE_PARTS})'
        ),
        re.compile(
            rf'(?m)(?:^[ \t>]*+|(?<=\\n))(?:(?P<secret>{ROWS_ABOVE}{KEY_END})|{ROWS_ABOVE})'
        ),
        re.compile(KEY_END),
    ),
)
