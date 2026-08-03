"""Executing a plan: write a file, commit it at the planned timestamp, repeat.

Kept apart from the menus so the whole write-and-commit loop can be tested
against a real throwaway repository without a terminal.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from random import Random
from typing import Callable

from . import journal, repo
from .config import Config
from .content import make_writer
from .journal import Entry, Run  # noqa: F401 - Run is re-exported for the menus
from .plan import Plan


@dataclass(slots=True)
class Outcome:
    run: Run
    made: int = 0
    # Slots that produced no diff — the writer wrote something byte-identical to
    # what was already there, so there was nothing to commit.
    empty: int = 0
    failures: list[tuple[datetime, str]] = field(default_factory=list)
    interrupted: bool = False


Progress = Callable[[int, int, datetime], None]


def execute(
    config: Config,
    plan: Plan,
    *,
    rng: Random | None = None,
    on_commit: Progress | None = None,
) -> Outcome:
    """Run the plan against the configured repository.

    Ctrl-C is safe: whatever has been committed by then is already in the
    journal, so it stays undoable. The commits themselves are never pushed.
    """
    root = config.repo
    if root is None:
        raise ValueError("no project folder set")

    rng = rng if rng is not None else Random(config.seed)
    writer = make_writer(config.content_mode, config.content_path, config.message_style)
    state = repo.state(root)

    run = Run(
        repo=str(root),
        started_at=datetime.now().astimezone().isoformat(timespec="seconds"),
        branch=state.branch,
        base_sha=state.head,
    )
    outcome = Outcome(run=run)
    total = plan.commits
    # Paths git already knows about, so `git add` can be skipped for them. A
    # banner run makes thousands of commits into the same one or two files.
    tracked: set[str] = set()

    try:
        for index, when in enumerate(plan.slots(), start=1):
            change = writer.write(root, when, rng)

            try:
                repo.commit(
                    root,
                    change.paths,
                    change.message,
                    when,
                    author_name=config.author_name,
                    author_email=config.author_email,
                    skip_hooks=config.skip_hooks,
                    stage=[path for path in change.paths if path not in tracked],
                )
            except repo.NothingToCommit:
                outcome.empty += 1
                continue
            except repo.GitError as exc:
                outcome.failures.append((when, str(exc)))
                continue

            # Only after the commit landed: a failed one leaves the path in
            # whatever state it was, so the next attempt must add it again.
            tracked.update(change.paths)

            run.entries.append(
                Entry(when=when.isoformat(timespec="seconds"),
                      message=change.message, paths=change.paths)
            )
            outcome.made += 1
            if on_commit is not None:
                on_commit(index, total, when)
    except KeyboardInterrupt:
        outcome.interrupted = run.interrupted = True

    if run.entries:
        run.head_sha = repo.head(root)
        journal.append(root, run)
    return outcome


@dataclass(frozen=True, slots=True)
class Rewind:
    runs: int
    commits: int
    # True when the repository had no commits before the run, so the generated
    # files are left behind on disk as untracked.
    files_left: bool


def removable(root: Path, runs: list[Run]) -> list[Run]:
    """Runs a single reset can take back, newest first.

    Walks backwards while each run ends exactly where the next one began. The
    chain stops at the first gap, because a gap means commits that are not ours
    sit in between — your own work, or someone else's — and a reset past them
    would take those too. Everything older than the gap stays put.
    """
    target = repo.head(root)
    chain: list[Run] = []
    for run in reversed([item for item in runs if item.entries]):
        if run.head != target:
            break
        chain.append(run)
        target = run.base_sha
    return chain


def undo(root: Path, chain: list[Run]) -> Rewind:
    """Move the branch back to where the oldest run in `chain` found it."""
    if not chain:
        raise repo.GitError("nothing here can be rewound.")

    state = repo.state(root)
    if state.head != chain[0].head:
        raise repo.GitError(
            "HEAD has moved since that run — undo would discard the newer commits too."
        )
    if state.dirty:
        raise repo.GitError("the working tree has uncommitted changes; commit or stash them first.")

    base = chain[-1].base_sha
    repo.rewind(root, base)
    journal.drop(root, chain)
    return Rewind(
        runs=len(chain),
        commits=sum(run.commits for run in chain),
        files_left=base is None,
    )
