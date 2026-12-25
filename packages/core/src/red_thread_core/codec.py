"""Every serialized format behind one Protocol: JSON and YAML to bytes or text, and back."""

import re
from dataclasses import dataclass
from itertools import chain
from typing import TYPE_CHECKING, Protocol, runtime_checkable

import msgspec
import yaml

from red_thread_core.dto import DTO
from red_thread_core.errors import MalformedDocumentError

if TYPE_CHECKING:
    from collections.abc import Iterator

type Encoded = bytes | str

TEXT_ENCODING = 'utf-8'
UNREADABLE = (msgspec.DecodeError, ValueError, LookupError, AttributeError)
LOADER = getattr(yaml, 'CSafeLoader', yaml.SafeLoader)
COMMENT = re.compile(r'[ \t]+#(?P<word>\S)?')
WRAPPED_COMMENT = re.compile(r'\s*\n[ \t]+#\S')
COMMENTED_KEY = re.compile(r'\s*\n[ \t]+#[A-Za-z_][\w-]*:(?:\s|$)')
CUT_VALUE = 'line {line}: " #" starts a comment in YAML and would cut this value short: quote it'
REPEATED_KEY = (
    'line {line}: the key {key!r} is there already, and only one of the two would be read'
)


@runtime_checkable
class Codec(Protocol):
    def encode(self, value: object) -> bytes: ...

    def encode_text(self, value: object) -> str: ...

    def decode[T](self, data: Encoded, shape: type[T]) -> T | MalformedDocumentError: ...


def as_text(data: bytes) -> str:
    return data.decode(TEXT_ENCODING)


class PlainValue(DTO, frozen=True, kw_only=True, gc=False):
    text: str
    end: int
    line: int

    @property
    def has_words(self) -> bool:
        return ' ' in self.text

    def loses_next_line(self, document: str) -> bool:
        if WRAPPED_COMMENT.match(document, self.end) is None:
            return False
        return self.has_words or COMMENTED_KEY.match(document, self.end) is None

    def loses_rest_of_line(self, document: str) -> bool:
        comment = COMMENT.match(document, self.end)
        if comment is None:
            return False
        return self.has_words or comment['word'] is not None

    def is_cut_in(self, document: str) -> bool:
        return self.loses_next_line(document) or self.loses_rest_of_line(document)


def list_plain_values(document: str) -> Iterator[PlainValue]:
    for event in yaml.parse(document, Loader=LOADER):
        if isinstance(event, yaml.ScalarEvent) and not event.style and event.end_mark:
            mark = event.end_mark
            yield PlainValue(text=event.value, end=mark.index, line=mark.line + 1)


def find_cut_value(document: str) -> PlainValue | None:
    values = list_plain_values(document)
    return next((value for value in values if value.is_cut_in(document)), None)


class RepeatedKey(DTO, frozen=True, kw_only=True, gc=False):
    name: str
    line: int


def list_children(node: yaml.Node) -> Iterator[yaml.Node]:
    if isinstance(node, yaml.MappingNode):
        yield from chain.from_iterable(node.value)
    if isinstance(node, yaml.SequenceNode):
        yield from (child for child in node.value if isinstance(child, yaml.Node))


def list_mappings(node: yaml.Node) -> Iterator[yaml.MappingNode]:
    if isinstance(node, yaml.MappingNode):
        yield node
    for child in list_children(node):
        yield from list_mappings(child)


def list_repeated_keys(mapping: yaml.MappingNode) -> Iterator[RepeatedKey]:
    keys = [key for key, _ in mapping.value]
    names = [(key.tag, key.value) for key in keys]
    for index, key in enumerate(keys):
        if names[index] in names[:index]:
            yield RepeatedKey(name=str(key.value), line=key.start_mark.line + 1)


def find_repeated_key(document: str) -> RepeatedKey | None:
    root = yaml.compose(document, Loader=LOADER)
    mappings = () if root is None else list_mappings(root)
    return next(chain.from_iterable(map(list_repeated_keys, mappings)), None)


def find_yaml_fault(document: str) -> str | None:
    cut = find_cut_value(document)
    if cut is not None:
        return CUT_VALUE.format(line=cut.line)

    repeated = find_repeated_key(document)
    if repeated is not None:
        return REPEATED_KEY.format(line=repeated.line, key=repeated.name)

    return None


@dataclass(slots=True, kw_only=True, frozen=True)
class JsonCodec:
    def encode(self, value: object) -> bytes:
        return msgspec.json.encode(value)

    def encode_text(self, value: object) -> str:
        return as_text(self.encode(value))

    def decode[T](self, data: Encoded, shape: type[T]) -> T | MalformedDocumentError:
        try:
            return msgspec.json.decode(data, type=shape)
        except UNREADABLE as error:
            return MalformedDocumentError(form='json', reason=str(error))


@dataclass(slots=True, kw_only=True, frozen=True)
class YamlCodec:
    def encode(self, value: object) -> bytes:
        return msgspec.yaml.encode(value)

    def encode_text(self, value: object) -> str:
        return as_text(self.encode(value))

    def decode[T](self, data: Encoded, shape: type[T]) -> T | MalformedDocumentError:
        try:
            text = as_text(data) if isinstance(data, bytes) else data
            decoded = msgspec.yaml.decode(text, type=shape)
            fault = find_yaml_fault(text)
        except UNREADABLE as error:
            return MalformedDocumentError(form='yaml', reason=str(error))

        if fault is not None:
            return MalformedDocumentError(form='yaml', reason=fault)

        return decoded


def create_json_codec() -> Codec:
    return JsonCodec()


def create_yaml_codec() -> Codec:
    return YamlCodec()
