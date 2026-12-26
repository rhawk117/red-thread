"""What stands after a secret-like name without being a secret: a type, a call, a reference."""

import re
from itertools import accumulate
from typing import TYPE_CHECKING

from red_thread_core.lines import find_fenced, number_lines
from red_thread_core.redaction.hits import Regions

if TYPE_CHECKING:
    from collections.abc import Iterator

    from red_thread_core.redaction.hits import Hit, Span

IDENT = r'[A-Za-z_]\w{0,60}+'
SEGMENT = r'[A-Za-z_]{1,60}(?:\d{1,2}[A-Za-z_]{0,60})?'
NAME_END = r'(?=$|[\s,;:)\]}\[({"\'`&|?*<>\\]|\.(?:\s|$))'

STRING = r'(?:"(?:[^"\\\n]|\\.){0,200}+"|\'(?:[^\'\\\n]|\\.){0,200}+\')'


def nest_arguments(inner: str) -> str:
    return rf'(?:[^()"\'\n]|\n[ \t]|{STRING}|\({inner}\)){{0,200}}+'


ARGUMENTS = nest_arguments(nest_arguments(nest_arguments(rf'(?:[^()"\'\n]|{STRING}){{0,200}}+')))
CLOSED = rf'{ARGUMENTS}\)(?!!?[\w@#$%^~])'
LEFT_OPEN = (
    r'(?:[^\n]{0,300}?(?:[(\[{,]|[ \t](?:[^\w\s]{1,3}|and|or|else|in|not)))?'
    r'[ \t]*(?:$|\n|`|(?<=[ \t])(?:#|//))'
)
CALL_START = rf'[&*!]{{0,2}}{IDENT}(?:(?:\??\.|::|->){IDENT}){{0,8}}[!?]?(?:<[^<>\s]{{0,60}}>)?\('
CALL = rf'{CALL_START}(?:["\'`]|{CLOSED}|{LEFT_OPEN})'
DOTTED = rf'[&*!]{{0,2}}{SEGMENT}(?:(?:\??\.|::|->){SEGMENT}){{1,8}}{NAME_END}'
REFERENCE = (
    r'(?:\$\{|\$\(|\{\{|\$[A-Z][A-Z0-9_]+(?!\w)|%[A-Z][A-Z0-9_]+%'
    rf'|\{{{SEGMENT}(?:\.{SEGMENT}){{0,8}}\}}'
    r'|<[A-Za-z_ .-]{1,60}>|\*{3}|\.{3})'
)
CODE = rf'\(?(?:{CALL}|{DOTTED}|{REFERENCE})'

BUILTIN = (
    r'(?:(?:u?int|float|complex)\d{0,3}|[iuf]\d{1,3}'
    r'|any|array|bool|boolean|byte|bytes|callable|char|date|datetime|dict|double|error|frozenset'
    r'|integer|list|long|map|never|null|number|object|rune|set|short|str|string|time|timedelta'
    r'|tuple|type|undefined|unknown|void)'
)
STATEMENT = r'(?:return|continue|assert|delete|global|import|nonlocal)(?![\w@#$%^+/~=-])'

SIGIL = r'(?:[&*?]|\[\]|\'static |mut |readonly ){0,4}'
SHORT_STRING = r'"[^"\n]{0,80}"'
SQUARE = (
    rf'\[(?:[^\[\]\n"]|{SHORT_STRING}'
    rf'|\[(?:[^\[\]\n"]|{SHORT_STRING}){{0,80}}+\]){{0,80}}+\]'
)
ANGLED = r'<(?:[^<>\n"]|<[^<>\n"]{0,80}>){0,80}>'
CLASS_NAME = (
    r'(?:SecretStr|(?:[A-Z][a-z0-9]{0,20}){0,4}(?:Bytes|Client|Config|Credentials|Factory|Header'
    r'|Manager|Provider|Service|Source|Storage|String|Token)s?)'
)
SURE_TYPE = (
    rf'{SIGIL}(?:(?:{BUILTIN}|{CLASS_NAME})(?![\w@#$%^+/~=-])'
    rf'|{IDENT}(?:\.{IDENT}){{0,8}}(?:{SQUARE}|{ANGLED}))'
)
TYPE_ATOM = (
    rf'{SIGIL}(?:{BUILTIN}\b|{IDENT}(?:(?:\.|::){IDENT}){{1,8}}|[A-Z]\w{{0,60}}'
    rf'|{IDENT}(?={SQUARE}|{ANGLED}))(?:{SQUARE}|{ANGLED})?[?!]?'
)
TYPE = rf'{TYPE_ATOM}(?:[ ]?\|[ ]?{TYPE_ATOM}){{0,4}}'

WORD = re.compile(r'\w+')
MODULE = re.compile(r'\b[a-z_]+\.(?=\w)')
TYPE_WORD = re.compile(rf'[A-Z]{{0,5}}(?:[A-Z][a-z]+)+|{BUILTIN}')
TICK = '`'


def is_type(text: str) -> bool:
    words = WORD.findall(MODULE.sub('', text))
    return bool(words) and all(map(TYPE_WORD.fullmatch, words))


def is_annotation(text: str, hit: Hit) -> bool:
    is_annotated = text[: hit.start].rstrip().endswith(':')
    return is_annotated and is_type(text[hit.start : hit.end])


def is_in_code_span(text: str, hit: Hit) -> bool:
    line_start = text.rfind('\n', 0, hit.start) + 1
    return text.count(TICK, line_start, hit.start) % 2 == 1


def find_fences(text: str) -> Iterator[Span]:
    lines = text.split('\n')
    fenced = find_fenced(number_lines(lines, 1))
    starts = accumulate((len(line) + 1 for line in lines), initial=0)
    for number, (start, line) in enumerate(zip(starts, lines, strict=False), 1):
        if number in fenced:
            yield start, start + len(line)


def drop_types(text: str, hits: list[Hit]) -> list[Hit]:
    return [hit for hit in hits if not is_annotation(text, hit)]


def drop_annotations(text: str, hits: list[Hit]) -> list[Hit]:
    annotations = {hit for hit in hits if is_annotation(text, hit)}
    if not annotations:
        return hits

    fences = Regions(spans=tuple(find_fences(text)))
    return [
        hit
        for hit in hits
        if hit not in annotations or not (is_in_code_span(text, hit) or fences.meet(hit.span))
    ]
