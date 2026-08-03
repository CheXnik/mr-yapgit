"""Everything that shells out to git.

Two rules run through all of it. Writes are always restricted to an explicit
pathspec, so a commit can never sweep up work the user had staged; and the
back-dating sets *both* GIT_AUTHOR_DATE and GIT_COMMITTER_DATE, because the
contribution graph reads the author date while `git log` sorts by the committer
one, and a commit with only the first faked looks obviously wrong locally.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Sequence

from .plan import stamp


class GitError(Exception):
    """A git command failed, or git is not usable here."""


class NothingToCommit(GitError):
    """The pathspec held no change, so git refused to make an empty commit."""


def _run(repo: Path | str, *args: str, env: dict[str, str] | None = None) -> str:
    try:
        proc = subprocess.run(
            ("git", "-C", str(repo), *args),
            capture_output=True,
            text=True,
            env=env,
        )
    except FileNotFoundError as exc:
        raise GitError("git is not installed, or not on PATH.") from exc
    except OSError as exc:
        raise GitError(f"could not run git: {exc}") from exc

    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        lines = [line for line in detail.splitlines() if line.strip()]
        raise GitError(" ".join(lines[:2]) if lines else f"git {args[0]} failed")
    return proc.stdout.strip()


# ---------------------------------------------------------------- inspection


@dataclass(frozen=True, slots=True)
class RepoState:
    """Everything the menus need to know about the target repository."""

    root: Path
    branch: str | None  # None when HEAD is detached
    head: str | None  # None in a repository with no commits yet
    author_name: str | None
    author_email: str | None
    dirty: tuple[str, ...]  # `git status --porcelain` lines
    total_commits: int

    @property
    def empty(self) -> bool:
        return self.head is None

    @property
    def has_identity(self) -> bool:
        return bool(self.author_name and self.author_email)


def toplevel(path: Path) -> Path:
    """The repository root containing `path`. Raises GitError if there is none."""
    if not path.is_dir():
        raise GitError(f"{path} is not a directory.")
    try:
        found = _run(path, "rev-parse", "--show-toplevel")
    except GitError as exc:
        raise GitError(f"{path} is not inside a git repository ({exc}).") from exc
    return Path(found).resolve()


def init(path: Path) -> Path:
    """Create a repository at `path`, and return its root."""
    path.mkdir(parents=True, exist_ok=True)
    _run(path, "init")
    return toplevel(path)


def head(root: Path) -> str | None:
    """The current commit, or None in a repository that has none yet."""
    try:
        return _run(root, "rev-parse", "HEAD")
    except GitError:
        return None  # unborn HEAD: a fresh repository with no commits


def state(root: Path) -> RepoState:
    current = head(root)

    if current is None:
        # `rev-parse --abbrev-ref` cannot resolve an unborn HEAD, but the
        # symbolic ref still names the branch the first commit would create.
        try:
            branch = _run(root, "symbolic-ref", "--short", "HEAD")
        except GitError:
            branch = None
    else:
        branch = _run(root, "rev-parse", "--abbrev-ref", "HEAD")
        if branch == "HEAD":
            branch = None  # detached

    status = _run(root, "status", "--porcelain")
    return RepoState(
        root=root,
        branch=branch,
        head=current,
        author_name=_config(root, "user.name"),
        author_email=_config(root, "user.email"),
        dirty=tuple(line for line in status.splitlines() if line.strip()),
        total_commits=int(_run(root, "rev-list", "--count", "HEAD")) if current else 0,
    )


def _config(root: Path, key: str) -> str | None:
    try:
        return _run(root, "config", "--get", key) or None
    except GitError:
        return None  # `config --get` exits 1 when the key is simply unset


def commit_days(root: Path) -> set[date]:
    """Every day that already carries at least one commit, by author date."""
    return set(commit_counts(root))


def commit_counts(root: Path) -> dict[date, int]:
    """Commits per day, by author date — what GitHub shades each cell against."""
    try:
        log = _run(root, "log", "--all", "--date=short", "--pretty=%ad")
    except GitError:
        return {}

    counts: dict[date, int] = {}
    for line in log.splitlines():
        try:
            day = date.fromisoformat(line.strip())
        except ValueError:
            continue
        counts[day] = counts.get(day, 0) + 1
    return counts


def index_dirty(root: Path) -> bool:
    """True when something is already staged — that work is not ours to commit."""
    proc = subprocess.run(
        ("git", "-C", str(root), "diff", "--cached", "--quiet"),
        capture_output=True,
        text=True,
    )
    return proc.returncode != 0


def recent(root: Path, count: int = 5) -> list[str]:
    try:
        log = _run(root, "log", f"-{count}", "--date=short", "--pretty=%h %ad %s")
    except GitError:
        return []
    return log.splitlines()


# ---------------------------------------------------------------- writing


def commit(
    root: Path,
    paths: Sequence[str],
    message: str,
    when: datetime,
    *,
    author_name: str | None = None,
    author_email: str | None = None,
    skip_hooks: bool = True,
    stage: Sequence[str] | None = None,
) -> None:
    """Stage exactly `paths` and commit them at `when`.

    `stage` narrows the `git add` to the paths that actually need it — a commit
    with a pathspec already picks up working-tree changes to files git knows
    about, so only brand-new ones have to be added. On a banner run that is
    thousands of subprocesses saved. Pass None to add everything.

    Raises NothingToCommit when the paths held no change, rather than making the
    caller pay for a `git status` before every single commit to find that out.
    """
    moment = stamp(when)
    env = dict(os.environ)
    env["GIT_AUTHOR_DATE"] = moment
    env["GIT_COMMITTER_DATE"] = moment
    if author_name:
        env["GIT_AUTHOR_NAME"] = env["GIT_COMMITTER_NAME"] = author_name
    if author_email:
        env["GIT_AUTHOR_EMAIL"] = env["GIT_COMMITTER_EMAIL"] = author_email

    # The pathspec on `commit` makes it a partial commit that ignores anything
    # else in the index, so staged work belonging to the user stays staged.
    pending = paths if stage is None else stage
    if pending:
        _run(root, "add", "--", *pending, env=env)

    # gc.auto off: a run makes thousands of commits, and letting git decide to
    # repack partway through stalls it for no benefit — the user can gc later.
    args = ["-c", "gc.auto=0", "commit", "-m", message]
    if skip_hooks:
        args.append("--no-verify")
    args += ["--", *paths]

    try:
        _run(root, *args, env=env)
    except GitError as exc:
        detail = str(exc)
        if "nothing to commit" in detail or "no changes added" in detail:
            raise NothingToCommit(detail) from exc
        raise


def rewind(root: Path, base: str | None) -> None:
    """Move the branch back to `base`, discarding everything after it.

    `base` of None means the repository had no commits at all before the run:
    the branch ref is deleted and the index emptied, which leaves the generated
    files on disk as untracked. Callers are expected to say so.
    """
    if base:
        _run(root, "reset", "--hard", base)
        return
    _run(root, "update-ref", "-d", "HEAD")
    _run(root, "read-tree", "--empty")
