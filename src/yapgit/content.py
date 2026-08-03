"""What actually lands in the files, and what the commit message says about it.

A commit needs a diff, so every mode writes something real. The message and the
written line are drawn from the same phrase, so the two agree with each other
rather than being independently random.

Writes are confined to the one file or folder chosen in the menu. Nothing here
ever touches a path it was not pointed at.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from random import Random
from typing import Protocol

MODES: dict[str, str] = {
    "log": "Activity log — one growing file, a line per commit",
    "daily": "Daily notes — one markdown file per day",
    "code": "Scratch code — small Python modules, a function per commit",
}

DEFAULT_PATHS: dict[str, str] = {
    "log": "ACTIVITY.md",
    "daily": "journal",
    "code": "scratch",
}

# Whether `content_path` names a file or the folder the files go in.
PATH_KIND: dict[str, str] = {"log": "file", "daily": "folder", "code": "folder"}

MESSAGE_STYLES: dict[str, str] = {
    "conventional": "Conventional commits — 'chore: tidy up the retry loop'",
    "plain": "Plain sentences — 'Tidy up the retry loop'",
}

_TOPICS: tuple[str, ...] = (
    "the cache layer",
    "the retry loop",
    "config parsing",
    "the CLI output",
    "error handling",
    "date handling",
    "the test fixtures",
    "logging",
    "the readme",
    "input validation",
    "the settings screen",
    "the progress bar",
    "path resolution",
    "the fixture helpers",
    "the argument parser",
    "the notes module",
)

# (conventional type, phrase template). The type is dropped in "plain" style.
_MESSAGES: tuple[tuple[str, str], ...] = (
    ("feat", "add a helper for {topic}"),
    ("feat", "extend {topic}"),
    ("fix", "handle an edge case in {topic}"),
    ("fix", "correct an off-by-one in {topic}"),
    ("chore", "tidy up {topic}"),
    ("chore", "bump the notes on {topic}"),
    ("docs", "document {topic}"),
    ("docs", "expand the notes on {topic}"),
    ("refactor", "simplify {topic}"),
    ("refactor", "pull a helper out of {topic}"),
    ("test", "cover {topic} with a test"),
    ("style", "reformat {topic}"),
    ("perf", "avoid extra work in {topic}"),
)


def pick_message(rng: Random, style: str) -> tuple[str, str]:
    """Return (phrase, commit message). The phrase also goes into the file."""
    kind, template = rng.choice(_MESSAGES)
    phrase = template.format(topic=rng.choice(_TOPICS))
    if style == "conventional":
        return phrase, f"{kind}: {phrase}"
    return phrase, phrase[0].upper() + phrase[1:]


@dataclass(frozen=True, slots=True)
class Change:
    """One commit's worth of work: repo-relative paths, and what to call it."""

    paths: tuple[str, ...]
    message: str


class Writer(Protocol):
    def write(self, root: Path, when: datetime, rng: Random) -> Change: ...


class LogWriter:
    """Appends one dated bullet to a single file. The least invasive mode."""

    def __init__(self, relative: str, style: str) -> None:
        self.relative = relative
        self.style = style

    def write(self, root: Path, when: datetime, rng: Random) -> Change:
        phrase, message = pick_message(rng, self.style)
        path = root / self.relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text("# Activity log\n\n", encoding="utf-8")
        with path.open("a", encoding="utf-8") as handle:
            handle.write(f"- {when:%Y-%m-%d %H:%M} — {phrase}\n")
        return Change((self.relative,), message)


class DailyWriter:
    """One markdown file per day, gaining a line per commit."""

    def __init__(self, relative: str, style: str) -> None:
        self.relative = relative
        self.style = style

    def write(self, root: Path, when: datetime, rng: Random) -> Change:
        phrase, message = pick_message(rng, self.style)
        relative = f"{self.relative}/{when:%Y-%m-%d}.md"
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(f"# {when:%Y-%m-%d}\n\n", encoding="utf-8")
        with path.open("a", encoding="utf-8") as handle:
            handle.write(f"- {when:%H:%M} — {phrase}\n")
        return Change((relative,), message)


class CodeWriter:
    """Small Python modules that grow a function at a time.

    Mostly appends to a module that already exists, and occasionally starts a
    new one, so the folder fills up gradually rather than all at once.
    """

    NEW_MODULE_CHANCE = 0.25

    def __init__(self, relative: str, style: str) -> None:
        self.relative = relative
        self.style = style

    def write(self, root: Path, when: datetime, rng: Random) -> Change:
        phrase, message = pick_message(rng, self.style)
        folder = root / self.relative
        folder.mkdir(parents=True, exist_ok=True)

        existing = sorted(path.name for path in folder.glob("*.py"))
        if not existing or rng.random() < self.NEW_MODULE_CHANCE:
            name = self._free_name(folder, _slug(phrase))
            relative = f"{self.relative}/{name}"
            (root / relative).write_text(
                f'"""Notes on {phrase}."""\n\nfrom __future__ import annotations\n',
                encoding="utf-8",
            )
        else:
            relative = f"{self.relative}/{rng.choice(existing)}"

        path = root / relative
        body = path.read_text(encoding="utf-8")
        function = self._free_function(body, when)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(f'\n\ndef {function}() -> bool:\n    """{phrase.capitalize()}."""\n    return True\n')
        return Change((relative,), message)

    @staticmethod
    def _free_name(folder: Path, slug: str) -> str:
        """`slug.py`, or `slug_2.py` when that is taken."""
        if not (folder / f"{slug}.py").exists():
            return f"{slug}.py"
        index = 2
        while (folder / f"{slug}_{index}.py").exists():
            index += 1
        return f"{slug}_{index}.py"

    @staticmethod
    def _free_function(body: str, when: datetime) -> str:
        """Seconds are enough to keep names apart; the suffix covers the rest."""
        base = f"check_{when:%Y%m%d_%H%M%S}"
        if f"def {base}(" not in body:
            return base
        index = 2
        while f"def {base}_{index}(" in body:
            index += 1
        return f"{base}_{index}"


_WRITERS: dict[str, type[LogWriter] | type[DailyWriter] | type[CodeWriter]] = {
    "log": LogWriter,
    "daily": DailyWriter,
    "code": CodeWriter,
}


def make_writer(mode: str, relative: str, style: str) -> Writer:
    try:
        factory = _WRITERS[mode]
    except KeyError:
        raise ValueError(f"unknown content mode {mode!r}") from None
    return factory(relative.strip("/"), style)


def path_problem(mode: str, value: str) -> str | None:
    """Why this target path cannot be used, or None if it is fine.

    The repository is someone's real project, so the tool refuses to be pointed
    at anything outside it, at git's own directory, or at a bare root.
    """
    text = value.strip()
    if not text:
        return "Enter a path inside the project"
    if Path(text).is_absolute() or text.startswith("~"):
        return "Must be relative to the project folder"
    parts = Path(text).parts
    if ".." in parts:
        return "Must stay inside the project folder"
    if parts and parts[0] == ".git":
        return "Not inside .git"
    if text in {".", "./"}:
        return "Pick a file or subfolder, not the project root"
    if PATH_KIND[mode] == "file" and text.endswith("/"):
        return "This mode writes one file — give it a filename"
    return None


def _slug(phrase: str) -> str:
    words = re.sub(r"[^a-z0-9]+", "_", phrase.lower()).strip("_").split("_")
    # Drop the leading verb and articles: "add a helper for the cache layer"
    # makes a better module name as "cache_layer".
    keep = [word for word in words[-3:] if word not in {"the", "a", "an", "for", "in", "of"}]
    return "_".join(keep) or "notes"
