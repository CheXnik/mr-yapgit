from __future__ import annotations

import subprocess
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Keep every test's config and run journal inside tmp_path."""
    monkeypatch.setenv("YAPGIT_HOME", str(tmp_path / "home"))
    yield tmp_path


@pytest.fixture
def git_repo(tmp_path) -> Path:
    """A throwaway repository with an identity and one real commit."""
    root = tmp_path / "project"
    root.mkdir()
    run = lambda *args: subprocess.run(("git", "-C", str(root), *args), check=True,
                                       capture_output=True, text=True)
    run("init", "-b", "main")
    run("config", "user.name", "Tester")
    run("config", "user.email", "tester@example.com")
    (root / "README.md").write_text("# project\n", encoding="utf-8")
    run("add", "README.md")
    run("commit", "-m", "initial commit")
    return root


@pytest.fixture
def empty_repo(tmp_path) -> Path:
    """A repository with an identity and no commits at all."""
    root = tmp_path / "fresh"
    root.mkdir()
    run = lambda *args: subprocess.run(("git", "-C", str(root), *args), check=True,
                                       capture_output=True, text=True)
    run("init", "-b", "main")
    run("config", "user.name", "Tester")
    run("config", "user.email", "tester@example.com")
    return root
