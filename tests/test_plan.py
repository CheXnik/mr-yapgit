"""The scheduler is pure, so it can be pinned down exactly."""

from __future__ import annotations

from datetime import date
from random import Random

import pytest

from yapgit import plan as planning
from yapgit.config import Config


def config(**overrides) -> Config:
    base = dict(
        repo_path="/tmp/whatever",
        date_from="2026-01-01",
        date_to="2026-01-31",
        commits_min=1,
        commits_max=3,
        rest_day_chance=0.0,
        hour_from=10,
        hour_to=22,
    )
    base.update(overrides)
    return Config(**base)


def test_every_day_is_active_when_nothing_is_skipped():
    result = planning.build(config(), rng=Random(1))
    assert result.active_days == 31
    assert result.skipped == 0


def test_counts_stay_inside_the_configured_range():
    result = planning.build(config(commits_min=2, commits_max=5), rng=Random(7))
    assert all(2 <= len(day.times) <= 5 for day in result.days)
    assert result.commits == sum(len(day.times) for day in result.days)


def test_times_are_inside_the_window_and_ascending():
    result = planning.build(config(hour_from=9, hour_to=12, commits_max=6), rng=Random(3))
    for day in result.days:
        assert list(day.times) == sorted(day.times)
        for moment in day.times:
            assert moment.date() == day.day
            assert 9 <= moment.hour < 12


def test_times_carry_a_local_offset():
    """Git needs a real offset; a naive timestamp would be interpreted as UTC."""
    result = planning.build(config(), rng=Random(5))
    assert all(moment.utcoffset() is not None for moment in result.slots())


def test_weekends_can_be_skipped():
    result = planning.build(config(skip_weekends=True), rng=Random(11))
    assert result.weekends == 9  # January 2026 has nine weekend days
    assert all(day.day.weekday() < 5 for day in result.days)


def test_days_that_already_have_commits_are_left_alone():
    taken = {date(2026, 1, 5), date(2026, 1, 6)}
    result = planning.build(config(skip_days_with_commits=True), existing_days=taken, rng=Random(2))
    assert result.already_committed == 2
    assert not taken & {day.day for day in result.days}


def test_existing_days_are_ignored_when_the_toggle_is_off():
    taken = {date(2026, 1, 5)}
    result = planning.build(config(skip_days_with_commits=False), existing_days=taken, rng=Random(2))
    assert result.already_committed == 0
    assert date(2026, 1, 5) in {day.day for day in result.days}


def test_a_certainty_of_rest_days_empties_the_plan():
    result = planning.build(config(rest_day_chance=1.0), rng=Random(4))
    assert result.commits == 0
    assert result.rest_days == 31


def test_a_zero_minimum_produces_quiet_days():
    result = planning.build(config(commits_min=0, commits_max=1), rng=Random(13))
    assert result.rest_days > 0
    assert all(day.times for day in result.days)  # no empty DayPlan is ever emitted


def test_the_same_seed_replays_the_same_plan():
    """The preview only means anything if a seeded run reproduces it."""
    first = planning.build(config(seed=42), rng=Random(42))
    second = planning.build(config(seed=42), rng=Random(42))
    assert list(first.slots()) == list(second.slots())


def test_months_are_summarised_in_calendar_order():
    result = planning.build(config(date_from="2026-01-01", date_to="2026-03-31"), rng=Random(8))
    months = result.by_month()
    assert [month for month, _ in months] == ["2026-01", "2026-02", "2026-03"]
    assert sum(count for _, count in months) == result.commits


@pytest.mark.parametrize(
    "overrides",
    [
        {"date_from": None, "date_to": None},
        {"date_from": "2026-02-01", "date_to": "2026-01-01"},
        {"commits_min": 5, "commits_max": 2},
        {"hour_from": 20, "hour_to": 20},
    ],
)
def test_unusable_settings_are_refused(overrides):
    with pytest.raises(ValueError):
        planning.build(config(**overrides), rng=Random(0))


def test_stamp_is_the_format_git_accepts():
    result = planning.build(config(date_from="2026-01-02", date_to="2026-01-02"), rng=Random(6))
    text = planning.stamp(next(result.slots()))
    assert text.startswith("2026-01-02T")
    assert text[-5] in "+-"  # ±HHMM offset, no colon
