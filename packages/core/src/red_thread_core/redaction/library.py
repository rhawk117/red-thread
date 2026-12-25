"""The detect-secrets detectors, with each part that ran in more than linear time bounded."""

import re
from functools import reduce
from typing import TYPE_CHECKING, TypeIs

from detect_secrets.core.plugins.util import get_mapping_from_secret_type_to_class
from detect_secrets.plugins.base import RegexBasedDetector
from detect_secrets.plugins.ip_public import IPPublicDetector

from red_thread_core.redaction.detectors import Detector

if TYPE_CHECKING:
    from collections.abc import Iterator

    from detect_secrets.plugins.base import BasePlugin

BOUNDED_PARTS = (
    (r'(?: *)(?:=|:|:=|=>| +|::)(?: *)', r'(?: *+(?:::|:=|=>|=|:) *+| ++)'),
    (r'\/\/.+\/:_authToken', r'\/\/.{1,200}\/:_authToken'),
    (r'sk-[A-Za-z0-9-_]*', r'sk-[A-Za-z0-9-_]{0,200}'),
    (r'eyJ[A-Za-z0-9-_=]+', r'eyJ[A-Za-z0-9-_=]{1,4000}'),
    (r',;=\s]+', r',;=\s]{1,256}'),
)


def label_for(secret_type: str) -> str:
    return re.sub(r'[^a-z0-9]+', '-', secret_type.lower()).strip('-')


def write_bound(source: str, part: tuple[str, str]) -> str:
    return source.replace(*part)


def bound_pattern(pattern: re.Pattern[str]) -> re.Pattern[str]:
    return re.compile(reduce(write_bound, BOUNDED_PARTS, pattern.pattern), pattern.flags)


def is_pattern_plugin(plugin: type[BasePlugin]) -> TypeIs[type[RegexBasedDetector]]:
    return issubclass(plugin, RegexBasedDetector) and plugin is not IPPublicDetector


def create_library_detectors() -> Iterator[Detector]:
    for create_plugin in filter(
        is_pattern_plugin, get_mapping_from_secret_type_to_class().values()
    ):
        plugin = create_plugin()
        yield Detector(
            label=label_for(plugin.secret_type), patterns=tuple(map(bound_pattern, plugin.denylist))
        )
