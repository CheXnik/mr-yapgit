"""On-disk configuration and paths.

Everything the app writes lives under `.yapgit/` next to this project,
so a run leaves nothing behind in the repository it operates on — that one only
ever receives the commits you asked for.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any

APP_DIR_NAME = ".yapgit"
CONFIG_FILE = "config.json"
RUNS_DIR = "runs"


def _install_root() -> Path:
    """The project directory, found by walking up to the pyproject.toml.

    Anchoring to the source tree rather than `Path.cwd()` is what makes state
    persistent: launching from another directory would otherwise create a fresh
    `.yapgit` there, silently losing the config and the run journal that
    "Remove generated commits" depends on.
    """
    here = Path(__file__).resolve()
    for candidate in here.parents:
        if (candidate / "pyproject.toml").is_file():
            return candidate
    # Installed as a normal wheel, so there is no project tree to live beside.
    return Path.home()


def app_dir() -> Path:
    """Root for the config file and the run journal."""
    override = os.environ.get("YAPGIT_HOME")
    base = Path(override) if override else _install_root() / APP_DIR_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def runs_dir() -> Path:
    path = app_dir() / RUNS_DIR
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_path() -> Path:
    return app_dir() / CONFIG_FILE


@dataclass(slots=True)
class Config:
    """Every knob the menus expose, persisted between runs."""

    # Absolute path to the git repository that receives the commits.
    repo_path: str | None = None

    # "range" spreads commits over a date range; "banner" draws text across one
    # year of the contribution graph. They share the repository, the hour
    # window and the content settings, and nothing else.
    fill_mode: str = "range"

    # --- range mode ---------------------------------------------------------
    # Inclusive ISO dates. Both ends must be set before anything can run.
    date_from: str | None = None
    date_to: str | None = None

    # Commits made on an active day: a random count in [min, max].
    commits_min: int = 1
    commits_max: int = 4

    # Days that get nothing at all. A flat wall of activity looks machine-made,
    # so some proportion of days is dropped at random by default.
    rest_day_chance: float = 0.2
    skip_weekends: bool = False
    # Leave days that already carry commits alone, so rerunning over the same
    # range tops up the gaps instead of doubling what is already there.
    skip_days_with_commits: bool = True

    # --- banner mode --------------------------------------------------------
    banner_text: str = ""
    banner_year: int | None = None
    banner_font: str = "auto"
    # How the background varies across the canvas. See art.SHADINGS. The counts
    # themselves are fixed — art.LEVELS — so there is nothing to scale.
    banner_shading: str = "noise"
    # Share of background cells left with no commits at all. Zero paints every
    # cell; raising it brings in the empty shade, which is the only tone the
    # four greens cannot supply, and makes the field look far less regular.
    banner_gaps: float = 0.0

    # --- shared -------------------------------------------------------------
    # Commit timestamps are drawn from this window, in local time.
    hour_from: int = 10
    hour_to: int = 22

    # What actually gets written. See content.MODES.
    content_mode: str = "log"
    content_path: str = "ACTIVITY.md"
    message_style: str = "conventional"

    # Repository hooks (pre-commit linters and friends) would fail a run on a
    # project that has them, and they have nothing to say about generated files.
    skip_hooks: bool = True

    # Overrides for the commit author. Empty means "whatever git is configured
    # with in that repository".
    author_name: str | None = None
    author_email: str | None = None

    # Fixing the seed makes the plan reproducible, so the preview matches the
    # run exactly. Left unset, every plan is different.
    seed: int | None = None

    # ------------------------------------------------------------------ derived

    @property
    def repo(self) -> Path | None:
        return Path(self.repo_path) if self.repo_path else None

    def span(self) -> tuple[date, date] | None:
        """The configured date range, or None if unset or unparseable."""
        if not (self.date_from and self.date_to):
            return None
        try:
            start = date.fromisoformat(self.date_from)
            end = date.fromisoformat(self.date_to)
        except ValueError:
            return None
        return (start, end) if start <= end else None

    @property
    def banner_mode(self) -> bool:
        return self.fill_mode == "banner"

    def problems(self) -> list[str]:
        """Everything standing between the current config and a run."""
        issues: list[str] = []
        if not self.repo_path:
            issues.append("no project folder set")
        elif not (Path(self.repo_path) / ".git").exists():
            issues.append("the project folder is not a git repository any more")

        if self.banner_mode:
            if not self.banner_text.strip():
                issues.append("no banner text set")
            if self.banner_year is None:
                issues.append("no banner year set")
        else:
            if not (self.date_from and self.date_to):
                issues.append("no date range set")
            elif self.span() is None:
                issues.append("the date range is backwards or unparseable")
            if self.commits_min > self.commits_max:
                issues.append("the minimum commits per day is above the maximum")
            if self.commits_max < 1:
                issues.append("the maximum commits per day is zero")

        if self.hour_from >= self.hour_to:
            issues.append("the daily time window is empty")
        if not self.content_path:
            issues.append("no target file or folder set")
        return issues

    @property
    def ready(self) -> bool:
        return not self.problems()

    # ------------------------------------------------------------------ storage

    def save(self) -> None:
        config_path().write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    @classmethod
    def load(cls) -> "Config":
        path = config_path()
        data: dict[str, Any] = {}
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                data = {}

        known = set(cls.__slots__)
        return cls(**{k: v for k, v in data.items() if k in known})
