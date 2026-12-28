"""A span of time and a local minute as text, and the pause between two reads."""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from time import perf_counter

import pytest
from hypothesis import given
from hypothesis import strategies as st
from red_thread_core.timekeeping import (
    BRIEFLY,
    Pause,
    SystemPause,
    write_elapsed,
    write_local_minute,
)

from tests.core.timekeeping.clock import MOMENT
from tests.params import as_params

UNIT = re.compile(r'(\d+) (min|h|d)')
UNIT_MINUTES = {'min': 1, 'h': 60, 'd': 24 * 60}
MINUTES_PER_DAY = 24 * 60


@dataclass(slots=True, kw_only=True, frozen=True)
class Span:
    name: str
    elapsed: timedelta
    written: str
    marks: tuple[pytest.MarkDecorator, ...] = ()


def span_cases() -> pytest.MarkDecorator:
    spans = (
        Span(name='hours', elapsed=timedelta(hours=2, minutes=10), written='2 h 10 min'),
        Span(name='whole-hours', elapsed=timedelta(hours=3), written='3 h'),
        Span(name='minutes', elapsed=timedelta(minutes=45, seconds=59), written='45 min'),
        Span(name='days', elapsed=timedelta(days=3, hours=4, minutes=50), written='3 d 4 h'),
        Span(name='whole-days', elapsed=timedelta(days=2, minutes=5), written='2 d'),
        Span(name='seconds', elapsed=timedelta(seconds=59), written=BRIEFLY),
        Span(name='nothing', elapsed=timedelta(), written=BRIEFLY),
        Span(name='backwards', elapsed=timedelta(hours=-1), written=BRIEFLY),
    )
    return pytest.mark.parametrize('span', as_params(spans))


def count_minutes(written: str) -> int:
    return sum(int(count) * UNIT_MINUTES[unit] for count, unit in UNIT.findall(written))


class TestWriteElapsed:
    minutes = st.integers(min_value=1, max_value=MINUTES_PER_DAY - 1)

    @span_cases()
    def test_a_span_is_written_in_its_two_largest_units(self, span: Span) -> None:
        assert write_elapsed(span.elapsed) == span.written

    @given(minutes=minutes)
    def test_a_span_below_a_day_loses_no_minute(self, minutes: int) -> None:
        assert count_minutes(write_elapsed(timedelta(minutes=minutes))) == minutes


class TestLocalMinute:
    def test_a_moment_is_written_in_the_time_zone_of_the_machine(self) -> None:
        day, minute, zone = write_local_minute(MOMENT).split(' ', 2)

        local = MOMENT.astimezone()
        assert datetime.fromisoformat(f'{day}T{minute}') == local.replace(tzinfo=None)
        assert zone == local.tzname()


class TestSystemPause:
    def test_the_system_pause_is_a_pause_that_waits(self) -> None:
        pause = SystemPause()
        started = perf_counter()

        pause.wait(0.02)

        assert isinstance(pause, Pause)
        assert perf_counter() - started >= 0.02
