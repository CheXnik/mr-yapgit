"""Turning the settings into a concrete list of commit timestamps.

Pure: no git, no filesystem. Given a config and the days that already carry
commits, it decides which days get how many commits and at what time of day.
Everything random comes from the passed-in `Random`, so a seeded plan replays
exactly — which is what lets the preview promise what the run will do.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from random import Random
from typing import Iterator

from .config import Config

# Saturday and Sunday, in `date.weekday()` numbering.
WEEKEND = frozenset({5, 6})


@dataclass(frozen=True, slots=True)
class DayPlan:
    day: date
    # Local, timezone-aware, ascending.
    times: tuple[datetime, ...]


@dataclass(frozen=True, slots=True)
class Plan:
    days: tuple[DayPlan, ...]
    # Why the other days in the range got nothing — shown in the preview so a
    # small plan over a wide range does not look like a bug.
    weekends: int = 0
    rest_days: int = 0
    already_committed: int = 0

    @property
    def commits(self) -> int:
        return sum(len(day.times) for day in self.days)

    @property
    def active_days(self) -> int:
        return len(self.days)

    @property
    def skipped(self) -> int:
        return self.weekends + self.rest_days + self.already_committed

    @property
    def span(self) -> tuple[date, date] | None:
        """First and last day that actually gets a commit."""
        if not self.days:
            return None
        return self.days[0].day, self.days[-1].day

    def slots(self) -> Iterator[datetime]:
        """Every commit timestamp, oldest first."""
        for day in self.days:
            yield from day.times

    def by_month(self) -> list[tuple[str, int]]:
        """(YYYY-MM, commits), in calendar order — the preview histogram."""
        months: dict[str, int] = {}
        for day in self.days:
            key = f"{day.day:%Y-%m}"
            months[key] = months.get(key, 0) + len(day.times)
        return sorted(months.items())


def build(
    config: Config,
    *,
    existing_days: frozenset[date] | set[date] = frozenset(),
    rng: Random | None = None,
) -> Plan:
    """Lay out the whole date range. Raises ValueError if the config is unusable."""
    span = config.span()
    if span is None:
        raise ValueError("the date range is not set")
    if config.commits_min > config.commits_max:
        raise ValueError("minimum commits per day is above the maximum")
    if config.hour_from >= config.hour_to:
        raise ValueError("the daily time window is empty")

    rng = rng if rng is not None else Random(config.seed)
    start, end = span

    days: list[DayPlan] = []
    weekends = rest_days = already = 0

    day = start
    while day <= end:
        if config.skip_weekends and day.weekday() in WEEKEND:
            weekends += 1
        elif config.skip_days_with_commits and day in existing_days:
            already += 1
        elif rng.random() < config.rest_day_chance:
            rest_days += 1
        else:
            count = rng.randint(config.commits_min, config.commits_max)
            if count <= 0:
                # commits_min can legitimately be 0, which is just another way
                # of asking for an occasional quiet day.
                rest_days += 1
            else:
                days.append(DayPlan(day, _times(day, count, config, rng)))
        day += timedelta(days=1)

    return Plan(tuple(days), weekends, rest_days, already)


def build_banner(
    config: Config,
    banner,
    *,
    existing: dict[date, int] | None = None,
    rng: Random | None = None,
) -> Plan:
    """Turn a painted banner into commit timestamps.

    Cells that already carry commits are topped up to the target rather than
    added to, so an interrupted run can be finished by rerunning it, and a
    second run over the same year is a no-op instead of a doubled picture.
    """
    if config.hour_from >= config.hour_to:
        raise ValueError("the daily time window is empty")

    rng = rng if rng is not None else Random(config.seed)
    counts = existing or {}

    days: list[DayPlan] = []
    for day, target in banner.cells():
        needed = target - counts.get(day, 0)
        if needed > 0:
            days.append(DayPlan(day, _times(day, needed, config, rng)))
    return Plan(tuple(days))


def _times(day: date, count: int, config: Config, rng: Random) -> tuple[datetime, ...]:
    """`count` random moments inside the day's configured hour window.

    Built naive and then localised: `astimezone()` on a naive datetime resolves
    the system offset *for that instant*, so dates on the other side of a DST
    switch get the offset that was actually in force back then.
    """
    low = config.hour_from * 3600
    high = config.hour_to * 3600
    midnight = datetime.combine(day, time())
    seconds = sorted(rng.randrange(low, high) for _ in range(count))
    return tuple((midnight + timedelta(seconds=offset)).astimezone() for offset in seconds)


def stamp(moment: datetime) -> str:
    """The timestamp format git accepts in GIT_AUTHOR_DATE."""
    return moment.strftime("%Y-%m-%dT%H:%M:%S%z")
