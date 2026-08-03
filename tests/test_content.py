"""What lands on disk, and the guard rails on where it is allowed to land."""

from __future__ import annotations

from datetime import datetime
from random import Random

import pytest

from yapgit.content import DEFAULT_PATHS, make_writer, path_problem, pick_message

WHEN = datetime(2026, 3, 14, 15, 9, 26)


def test_log_mode_starts_a_file_and_then_appends(tmp_path):
    writer = make_writer("log", "ACTIVITY.md", "conventional")
    first = writer.write(tmp_path, WHEN, Random(1))
    writer.write(tmp_path, WHEN.replace(hour=18), Random(2))

    body = (tmp_path / "ACTIVITY.md").read_text(encoding="utf-8")
    assert body.startswith("# Activity log")
    assert body.count("\n- ") == 2
    assert "2026-03-14 15:09" in body
    assert first.paths == ("ACTIVITY.md",)


def test_daily_mode_writes_one_file_per_day(tmp_path):
    writer = make_writer("daily", "journal", "plain")
    writer.write(tmp_path, WHEN, Random(1))
    writer.write(tmp_path, WHEN.replace(hour=20), Random(2))
    change = writer.write(tmp_path, WHEN.replace(day=15), Random(3))

    assert sorted(p.name for p in (tmp_path / "journal").iterdir()) == [
        "2026-03-14.md", "2026-03-15.md",
    ]
    assert (tmp_path / "journal" / "2026-03-14.md").read_text(encoding="utf-8").count("\n- ") == 2
    assert change.paths == ("journal/2026-03-15.md",)


def test_code_mode_only_ever_writes_valid_python(tmp_path):
    writer = make_writer("code", "scratch", "conventional")
    rng = Random(5)
    for minute in range(25):
        writer.write(tmp_path, WHEN.replace(minute=minute % 60, second=minute), rng)

    modules = sorted((tmp_path / "scratch").glob("*.py"))
    assert len(modules) > 1  # new files appear as it goes, not all at once
    for module in modules:
        compile(module.read_text(encoding="utf-8"), str(module), "exec")


def test_code_mode_never_reuses_a_function_name(tmp_path):
    """Two commits in the same second must not collide into a syntax clash."""
    writer = make_writer("code", "scratch", "plain")
    rng = Random(0)
    for _ in range(4):
        writer.write(tmp_path, WHEN, rng)

    names = [
        line for module in (tmp_path / "scratch").glob("*.py")
        for line in module.read_text(encoding="utf-8").splitlines()
        if line.startswith("def ")
    ]
    assert len(names) == len(set(names)) == 4


def test_writes_stay_under_the_configured_folder(tmp_path):
    writer = make_writer("daily", "nested/deeper", "plain")
    change = writer.write(tmp_path, WHEN, Random(1))
    assert change.paths[0].startswith("nested/deeper/")
    assert (tmp_path / change.paths[0]).is_file()


def test_conventional_messages_carry_a_type():
    _, message = pick_message(Random(3), "conventional")
    assert message.split(":")[0] in {
        "feat", "fix", "chore", "docs", "refactor", "test", "style", "perf",
    }


def test_plain_messages_are_sentences():
    phrase, message = pick_message(Random(3), "plain")
    assert ":" not in message
    assert message[0].isupper()
    assert message.lower() == phrase.lower()


@pytest.mark.parametrize(
    "value",
    ["/etc/passwd", "~/notes", "../outside", "a/../../outside", ".git/hooks", ".", ""],
)
def test_paths_outside_the_project_are_refused(value):
    assert path_problem("daily", value) is not None


def test_sensible_paths_are_accepted():
    assert path_problem("log", "ACTIVITY.md") is None
    assert path_problem("daily", "journal/2026") is None
    assert path_problem("code", "scratch") is None


def test_every_mode_has_a_default_path_that_passes_its_own_check():
    for mode, default in DEFAULT_PATHS.items():
        assert path_problem(mode, default) is None


def test_an_unknown_mode_is_an_error():
    with pytest.raises(ValueError):
        make_writer("telepathy", "somewhere", "plain")
