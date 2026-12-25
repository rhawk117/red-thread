"""Every serialized format behind one Protocol: JSON and YAML to bytes or text, and back."""

import re
from dataclasses import dataclass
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
CUT_VALUE = 'line {line}: " #" starts a comment in YAML and would cut this value short: quote it'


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

    def is_cut_in(self, document: str) -> bool:
        comment = COMMENT.match(document, self.end)
        if comment is None:
            return False
        return ' ' in self.text or comment['word'] is not None


def list_plain_values(document: str) -> Iterator[PlainValue]:
    for event in yaml.parse(document, Loader=LOADER):
        if isinstance(event, yaml.ScalarEvent) and not event.style and event.end_mark:
            mark = event.end_mark
            yield PlainValue(text=event.value, end=mark.index, line=mark.line + 1)


def find_cut_value(document: str) -> PlainValue | None:
    values = list_plain_values(document)
    return next((value for value in values if value.is_cut_in(document)), None)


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
            cut = find_cut_value(text)
        except UNREADABLE as error:
            return MalformedDocumentError(form='yaml', reason=str(error))

        if cut is not None:
            return MalformedDocumentError(form='yaml', reason=CUT_VALUE.format(line=cut.line))

        return decoded


def create_json_codec() -> Codec:
    return JsonCodec()


def create_yaml_codec() -> Codec:
    return YamlCodec()
