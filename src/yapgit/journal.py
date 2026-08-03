"""The run journal: what was committed where, so a run can be undone.

One file per target repository, holding a list of runs. Each run remembers the
sha the branch sat on before it started, which is the only thing "Undo the last
run" actually needs — the commit list is there so the screen can describe what
it is about to throw away.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .config import runs_dir


@dataclass(frozen=True, slots=True)
class Entry:
    when: str  # ISO timestamp the commit was dated at
    message: str
    paths: tuple[str, ...]


@dataclass(slots=True)
class Run:
    repo: str
    started_at: str
    branch: str | None
    # None when the repository had no commits at all before this run.
    base_sha: str | None
    # Where the branch ended up. Recorded once at the end rather than per
    # commit: asking git for the sha after every single one costs more than
    # everything else the loop does, and only the last one is ever used.
    head_sha: str | None = None
    entries: list[Entry] = field(default_factory=list)
    # A run stopped with Ctrl-C is still recorded, so its commits stay undoable.
    interrupted: bool = False

    @property
    def commits(self) -> int:
        return len(self.entries)

    @property
    def head(self) -> str | None:
        return self.head_sha

    @property
    def span(self) -> tuple[str, str] | None:
        if not self.entries:
            return None
        return self.entries[0].when[:10], self.entries[-1].when[:10]


def path_for(repo: Path) -> Path:
    """A stable, readable filename per repository path.

    Resolved first, and that is not a detail: on macOS `/var` is a symlink to
    `/private/var`, so the same repository reached two ways hashes two ways and
    a run recorded under one path is invisible from the other. Undo would then
    report nothing to remove for commits it had just made.
    """
    try:
        canonical = repo.resolve()
    except OSError:  # pragma: no cover - unreadable parent, nothing better to do
        canonical = repo
    digest = hashlib.sha1(str(canonical).encode("utf-8")).hexdigest()[:8]
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", canonical.name).strip("-") or "repo"
    return runs_dir() / f"{slug}-{digest}.json"


def load(repo: Path) -> list[Run]:
    path = path_for(repo)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []
    if not isinstance(data, list):
        return []

    runs: list[Run] = []
    for item in data:
        try:
            rows = item.get("entries", [])
            entries = [
                Entry(
                    when=str(row["when"]),
                    message=str(row["message"]),
                    paths=tuple(row.get("paths", ())),
                )
                for row in rows
            ]
            head = item.get("head_sha")
            if head is None and rows:
                # Journals written before the sha moved off the entries.
                head = rows[-1].get("sha")
            runs.append(
                Run(
                    repo=str(item["repo"]),
                    started_at=str(item["started_at"]),
                    branch=item.get("branch"),
                    base_sha=item.get("base_sha"),
                    head_sha=head,
                    entries=entries,
                    interrupted=bool(item.get("interrupted", False)),
                )
            )
        except (KeyError, TypeError):
            continue  # a hand-edited or half-written record is not worth dying over
    return runs


def save(repo: Path, runs: list[Run]) -> None:
    payload: list[dict[str, Any]] = [asdict(run) for run in runs]
    path_for(repo).write_text(json.dumps(payload, indent=2), encoding="utf-8")


def append(repo: Path, run: Run) -> None:
    runs = load(repo)
    runs.append(run)
    save(repo, runs)


def last(repo: Path) -> Run | None:
    """The most recent run that actually produced commits."""
    for run in reversed(load(repo)):
        if run.entries:
            return run
    return None


def drop(repo: Path, runs: list[Run]) -> None:
    """Forget runs — called once their commits have been rewound."""
    gone = {(run.started_at, run.head) for run in runs}
    save(repo, [item for item in load(repo) if (item.started_at, item.head) not in gone])
