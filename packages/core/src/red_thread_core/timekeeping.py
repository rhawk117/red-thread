"""Time in one place: the clock that stamps a record, moments and spans as text, and deadlines."""

import time
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Protocol, runtime_checkable

MOMENT_PRECISION = 'seconds'
LOCAL_MINUTE = '%Y-%m-%d %H:%M %Z'
MINUTE = timedelta(minutes=1)
MINUTES_PER_HOUR = 60
HOURS_PER_DAY = 24
BRIEFLY = 'under 1 min'


@runtime_checkable
class Clock(Protocol):
    def now(self) -> datetime: ...


@dataclass(slots=True, kw_only=True, frozen=True)
class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC).replace(microsecond=0)


@runtime_checkable
class Pause(Protocol):
    def wait(self, seconds: float) -> None: ...


@dataclass(slots=True, kw_only=True, frozen=True)
class SystemPause:
    def wait(self, seconds: float) -> None:
        time.sleep(seconds)


def write_elapsed(elapsed: timedelta) -> str:
    hours, minutes = divmod(max(elapsed, timedelta()) // MINUTE, MINUTES_PER_HOUR)
    days, left = divmod(hours, HOURS_PER_DAY)
    units = ((days, 'd'), (left, 'h')) if days else ((hours, 'h'), (minutes, 'min'))
    return ' '.join(f'{count} {unit}' for count, unit in units if count) or BRIEFLY


def write_local_minute(moment: datetime) -> str:
    return moment.astimezone().strftime(LOCAL_MINUTE)


def write_moment(moment: datetime) -> str:
    return moment.isoformat(timespec=MOMENT_PRECISION)


def write_compact_day(day: date) -> str:
    return day.isoformat().replace('-', '')


def read_day(text: str) -> date | None:
    try:
        day = date.fromisoformat(text)
    except ValueError:
        return None
    return day


@dataclass(slots=True, kw_only=True, frozen=True)
class Deadline:
    expires_at: float

    def is_expired(self, *_progress: object) -> bool:
        return time.monotonic() >= self.expires_at


def start_deadline(seconds: float) -> Deadline:
    return Deadline(expires_at=time.monotonic() + seconds)
