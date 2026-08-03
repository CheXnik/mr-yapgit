"""The write-and-commit loop, against real throwaway repositories."""

from __future__ import annotations

import subprocess
from datetime import date
from random import Random

import pytest

from yapgit import art, journal, plan as planning, repo, runner
from yapgit.config import Config


def git(root, *args) -> str:
    return subprocess.run(
        ("git", "-C", str(root), *args), check=True, capture_output=True, text=True
    ).stdout.strip()


def config(root, **overrides) -> Config:
    base = dict(
        repo_path=str(root),
        date_from="2026-01-05",
        date_to="2026-01-09",
        commits_min=1,
        commits_max=2,
        rest_day_chance=0.0,
        skip_days_with_commits=False,
        seed=1,
    )
    base.update(overrides)
    return Config(**base)


def run(root, **overrides):
    settings = config(root, **overrides)
    plan = planning.build(settings, rng=Random(settings.seed))
    return settings, plan, runner.execute(settings, plan, rng=Random(settings.seed))


# ---------------------------------------------------------------- committing


def test_every_planned_slot_becomes_a_commit(git_repo):
    _, plan, outcome = run(git_repo)
    assert outcome.made == plan.commits
    assert not outcome.failures
    assert int(git(git_repo, "rev-list", "--count", "HEAD")) == plan.commits + 1


def test_commits_carry_the_planned_dates(git_repo):
    _, plan, _ = run(git_repo)
    planned = [f"{moment:%Y-%m-%d}" for moment in plan.slots()]
    logged = git(git_repo, "log", f"-{len(planned)}", "--date=short", "--pretty=%ad").splitlines()
    assert list(reversed(logged)) == planned


def test_the_committer_date_is_faked_too(git_repo):
    """Only faking the author date leaves `git log` sorting them at today."""
    run(git_repo)
    author, committer = git(git_repo, "log", "-1", "--pretty=%aI%n%cI").splitlines()
    assert author == committer
    assert author.startswith("2026-01-09")


def test_the_working_tree_is_left_clean(git_repo):
    run(git_repo)
    assert git(git_repo, "status", "--porcelain") == ""


def test_only_the_target_file_is_ever_touched(git_repo):
    run(git_repo)
    touched = set(git(git_repo, "log", "--name-only", "--pretty=", "HEAD~1..HEAD").split())
    assert touched == {"ACTIVITY.md"}


def test_unrelated_staged_work_is_not_swept_into_a_commit(git_repo):
    """A pathspec commit is what keeps someone else's staged work out of ours."""
    (git_repo / "mine.txt").write_text("my own work\n", encoding="utf-8")
    git(git_repo, "add", "mine.txt")

    run(git_repo)

    assert "mine.txt" in git(git_repo, "diff", "--cached", "--name-only")
    assert "mine.txt" not in git(git_repo, "log", "--name-only", "--pretty=")


def test_the_author_can_be_overridden(git_repo):
    run(git_repo, author_name="Ghost", author_email="ghost@example.com")
    assert git(git_repo, "log", "-1", "--pretty=%an <%ae>") == "Ghost <ghost@example.com>"


def test_a_repository_with_no_commits_gets_its_first_one(empty_repo):
    _, plan, outcome = run(empty_repo)
    assert outcome.made == plan.commits
    assert int(git(empty_repo, "rev-list", "--count", "HEAD")) == plan.commits


def test_code_mode_commits_compile(git_repo):
    run(git_repo, content_mode="code", content_path="scratch", commits_max=3)
    for module in (git_repo / "scratch").glob("*.py"):
        compile(module.read_text(encoding="utf-8"), str(module), "exec")


def test_hooks_can_be_skipped(git_repo):
    hook = git_repo / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)

    _, plan, outcome = run(git_repo, skip_hooks=True)
    assert outcome.made == plan.commits


def test_a_rejecting_hook_is_reported_rather_than_crashing(git_repo):
    hook = git_repo / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)

    _, plan, outcome = run(git_repo, skip_hooks=False)
    assert outcome.made == 0
    assert len(outcome.failures) == plan.commits


# ---------------------------------------------------------------- history


def test_existing_commit_days_are_visible_to_the_planner(git_repo):
    run(git_repo)
    days = repo.commit_days(git_repo)
    assert {date(2026, 1, 5), date(2026, 1, 9)} <= days


def test_rerunning_over_the_same_range_tops_up_instead_of_doubling(git_repo):
    settings = config(git_repo, skip_days_with_commits=True)
    first = planning.build(settings, rng=Random(1))
    runner.execute(settings, first, rng=Random(1))

    second = planning.build(settings, existing_days=repo.commit_days(git_repo), rng=Random(2))
    assert second.commits == 0
    assert second.already_committed == 5


# ---------------------------------------------------------------- banner mode


def tiny_banner(**overrides):
    """A two-column banner, so the commit loop can be exercised in seconds.

    A real year is 357 cells and well over a thousand commits — far too slow for
    a test, and the geometry is covered exhaustively in test_art.
    """
    settings = dict(counts=tuple((1, 3) for _ in range(art.HEIGHT)))
    settings.update(overrides)
    return art.Banner(
        year=2020, start=date(2020, 1, 5), weeks=2, font="big", text="X",
        shading="none", **settings,
    )


def test_a_banner_becomes_exactly_the_commits_it_asks_for(git_repo):
    banner = tiny_banner()
    settings = config(git_repo)
    plan = planning.build_banner(settings, banner, rng=Random(1))
    outcome = runner.execute(settings, plan, rng=Random(1))

    assert outcome.made == plan.commits == banner.total == 28
    counts = repo.commit_counts(git_repo)
    assert all(counts[day] == want for day, want in banner.cells())


def test_a_banner_only_touches_its_own_dates(git_repo):
    banner = tiny_banner()
    settings = config(git_repo)
    runner.execute(settings, planning.build_banner(settings, banner, rng=Random(1)), rng=Random(1))

    painted = {day for day, _ in banner.cells()}
    logged = set(repo.commit_counts(git_repo)) - {date.today()}  # the fixture's own commit
    assert logged <= painted


def test_redrawing_the_same_banner_tops_up_rather_than_doubling(git_repo):
    banner = tiny_banner()
    settings = config(git_repo)
    runner.execute(settings, planning.build_banner(settings, banner, rng=Random(1)), rng=Random(1))

    again = planning.build_banner(
        settings, banner, existing=repo.commit_counts(git_repo), rng=Random(2)
    )
    assert again.commits == 0


def test_an_interrupted_banner_is_finished_by_running_it_again(git_repo):
    banner = tiny_banner()
    settings = config(git_repo)

    half = planning.build_banner(settings, banner, rng=Random(1))
    # Stop after the first column, as a Ctrl-C partway through would.
    partial = planning.Plan(half.days[: art.HEIGHT])
    runner.execute(settings, partial, rng=Random(1))

    rest = planning.build_banner(
        settings, banner, existing=repo.commit_counts(git_repo), rng=Random(2)
    )
    runner.execute(settings, rest, rng=Random(2))

    counts = repo.commit_counts(git_repo)
    assert all(counts[day] == want for day, want in banner.cells())


def test_days_that_already_have_more_than_the_target_are_left_alone(git_repo):
    banner = tiny_banner()
    settings = config(git_repo)
    crowded = {day: 99 for day, _ in banner.cells()}
    assert planning.build_banner(settings, banner, existing=crowded, rng=Random(1)).commits == 0


# ---------------------------------------------------------------- undo


def test_undo_puts_the_branch_back(git_repo):
    before = git(git_repo, "rev-parse", "HEAD")
    run(git_repo)
    assert git(git_repo, "rev-parse", "HEAD") != before

    rewind = runner.undo(git_repo, [journal.last(git_repo)])
    assert rewind.commits > 0 and rewind.runs == 1
    assert git(git_repo, "rev-parse", "HEAD") == before
    assert not (git_repo / "ACTIVITY.md").exists()
    assert journal.last(git_repo) is None


def test_undo_on_a_formerly_empty_repository_empties_the_branch(empty_repo):
    run(empty_repo)
    rewind = runner.undo(empty_repo, [journal.last(empty_repo)])

    assert rewind.files_left is True
    assert repo.state(empty_repo).empty
    # The generated file is deliberately left on disk, untracked.
    assert (empty_repo / "ACTIVITY.md").exists()
    assert git(empty_repo, "status", "--porcelain") == "?? ACTIVITY.md"


def test_undo_refuses_once_head_has_moved_on(git_repo):
    run(git_repo)
    (git_repo / "later.txt").write_text("real work\n", encoding="utf-8")
    git(git_repo, "add", "later.txt")
    git(git_repo, "commit", "-m", "real work")

    with pytest.raises(repo.GitError, match="HEAD has moved"):
        runner.undo(git_repo, [journal.last(git_repo)])


def test_undo_refuses_on_a_dirty_tree(git_repo):
    run(git_repo)
    (git_repo / "README.md").write_text("# edited\n", encoding="utf-8")

    with pytest.raises(repo.GitError, match="uncommitted changes"):
        runner.undo(git_repo, [journal.last(git_repo)])


def test_every_run_can_be_removed_in_one_go(git_repo):
    """Starting over: wipe everything generated, then draw again."""
    before = git(git_repo, "rev-parse", "HEAD")
    for seed in (1, 2, 3):
        run(git_repo, seed=seed, date_from="2026-02-01", date_to="2026-02-03")

    recorded = [item for item in journal.load(git_repo) if item.entries]
    assert len(recorded) == 3

    chain = runner.removable(git_repo, recorded)
    assert len(chain) == 3
    assert chain[0].started_at >= chain[-1].started_at  # newest first

    rewind = runner.undo(git_repo, chain)
    assert rewind.runs == 3
    assert rewind.commits == sum(item.commits for item in recorded)
    assert git(git_repo, "rev-parse", "HEAD") == before
    assert journal.load(git_repo) == []


def test_a_wipe_stops_at_commits_that_are_not_ours(git_repo):
    """Your own work between two runs is a wall, not something to reset past."""
    run(git_repo, seed=1, date_from="2026-02-01", date_to="2026-02-02")
    mine = git_repo / "mine.txt"
    mine.write_text("my own work\n", encoding="utf-8")
    git(git_repo, "add", "mine.txt")
    git(git_repo, "commit", "-m", "real work")
    run(git_repo, seed=2, date_from="2026-03-01", date_to="2026-03-02")

    recorded = [item for item in journal.load(git_repo) if item.entries]
    chain = runner.removable(git_repo, recorded)

    assert len(recorded) == 2 and len(chain) == 1  # only the newer one is reachable
    runner.undo(git_repo, chain)
    assert git(git_repo, "log", "-1", "--pretty=%s") == "real work"
    assert mine.exists()
    assert len(journal.load(git_repo)) == 1  # the stranded run is still on record


def test_nothing_is_removable_once_head_has_moved(git_repo):
    run(git_repo)
    (git_repo / "later.txt").write_text("later\n", encoding="utf-8")
    git(git_repo, "add", "later.txt")
    git(git_repo, "commit", "-m", "later")

    assert runner.removable(git_repo, journal.load(git_repo)) == []


def test_wiping_then_redrawing_gives_the_new_picture_not_a_merge(git_repo):
    """The reason a wipe exists: settings changed, and topping up cannot shrink."""
    settings = config(git_repo)
    bright = tiny_banner(counts=tuple((5, 5) for _ in range(art.HEIGHT)))
    runner.execute(settings, planning.build_banner(settings, bright, rng=Random(1)), rng=Random(1))

    dim = tiny_banner(counts=tuple((1, 1) for _ in range(art.HEIGHT)))
    topped_up = planning.build_banner(
        settings, dim, existing=repo.commit_counts(git_repo), rng=Random(2)
    )
    assert topped_up.commits == 0  # cannot take commits away

    runner.undo(git_repo, runner.removable(git_repo, journal.load(git_repo)))
    fresh = planning.build_banner(
        settings, dim, existing=repo.commit_counts(git_repo), rng=Random(2)
    )
    runner.execute(settings, fresh, rng=Random(2))

    counts = repo.commit_counts(git_repo)
    assert all(counts[day] == want for day, want in dim.cells())


def test_the_journal_records_what_was_made(git_repo):
    _, plan, _ = run(git_repo)
    recorded = journal.last(git_repo)
    assert recorded is not None
    assert recorded.commits == plan.commits
    assert recorded.branch == "main"
    assert recorded.span == ("2026-01-05", "2026-01-09")


def test_runs_are_journalled_per_repository(git_repo, empty_repo):
    run(git_repo)
    assert journal.last(empty_repo) is None
    assert journal.last(git_repo) is not None


def test_a_run_is_found_however_the_path_was_spelled(git_repo, tmp_path):
    """Same repository, different spelling of the path — one journal, not two.

    A symlinked parent is the everyday case: on macOS /var is a link to
    /private/var, so a run recorded under one form was invisible from the other
    and undo reported nothing to remove.
    """
    run(git_repo)
    recorded = journal.last(git_repo)
    assert recorded is not None

    link = tmp_path / "by-another-name"
    link.symlink_to(git_repo)
    assert journal.last(link) is not None
    assert journal.last(link).head == recorded.head

    indirect = git_repo.parent / "." / git_repo.name
    assert journal.last(indirect) is not None
