"""Every menu entry has to actually do something.

A row whose value no longer matches its handler is invisible: the menu still
draws it, selecting it just silently returns. That happened once, when a setting
was renamed and its `elif` was not, so it is pinned down here.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from yapgit import cli
from yapgit.cli import App
from yapgit.config import Config

# The sub-menu builders. Each returns (label, handler) rows.
SUBMENUS = ("banner_entries", "look_entries", "schedule_entries",
            "content_entries", "settings_entries")


def app(**overrides) -> App:
    instance = App()
    instance.config = Config(repo_path="/tmp/whatever", **overrides)
    return instance


@pytest.mark.parametrize("fill_mode", ["range", "banner"])
def test_every_menu_row_is_a_plain_string(fill_mode):
    """A row built from (style, text) fragments is the one row that never lights up.

    questionary renders a list title with `tokens.extend(title)` and never adds
    the `highlighted` class, so the cursor lands on it and nothing changes. The
    fix is to keep every title a string; this is what stops one creeping back.
    """
    instance = app(fill_mode=fill_mode, banner_year=2020, banner_text="HI")
    for choice in instance.main_menu_choices():
        assert isinstance(choice.title, str), f"{choice.value!r} will not highlight"
    for builder in SUBMENUS:
        for label, _ in getattr(instance, builder)():
            assert isinstance(label, str)


def test_no_menu_anywhere_is_built_from_fragments():
    """The inline menus too — date presets, the rhythm toggles, the rewind picker."""
    source = Path(cli.__file__).read_text(encoding="utf-8")
    assert "Choice([" not in source, "a Choice was given a fragment list again"
    assert "plain(" not in source and "dim(" not in source


@pytest.mark.parametrize("fill_mode", ["range", "banner"])
def test_main_menu_entries_all_have_handlers(fill_mode):
    instance = app(fill_mode=fill_mode)
    handlers = instance.actions()
    for choice in instance.main_menu_choices():
        assert choice.value == "quit" or choice.value in handlers, (
            f"main menu row {choice.value!r} runs nothing"
        )


@pytest.mark.parametrize("fill_mode", ["range", "banner"])
def test_no_handler_is_unreachable(fill_mode):
    """The other direction: a handler nothing can select is dead code."""
    instance = app(fill_mode=fill_mode)
    reachable = {choice.value for choice in instance.main_menu_choices()}
    # Each mode shows its own rows, so only the union covers everything.
    other = app(fill_mode="banner" if fill_mode == "range" else "range")
    reachable |= {choice.value for choice in other.main_menu_choices()}
    assert set(instance.actions()) <= reachable


@pytest.mark.parametrize("builder", SUBMENUS)
def test_submenu_rows_are_callable(builder):
    instance = app(fill_mode="banner", banner_year=2020, banner_text="HI")
    rows = getattr(instance, builder)()
    assert rows, f"{builder} is empty"
    for label, handler in rows:
        assert isinstance(label, str) and label.strip()
        assert callable(handler), f"{builder} row {label!r} runs nothing"


@pytest.mark.parametrize("builder", SUBMENUS)
def test_submenu_labels_are_distinct(builder):
    instance = app(fill_mode="banner", banner_year=2020, banner_text="HI")
    labels = [label for label, _ in getattr(instance, builder)()]
    assert len(labels) == len(set(labels))


def test_every_settings_row_shows_its_current_value():
    """A settings row that does not say what it is set to is a trap."""
    instance = app(banner_shading="radial", banner_gaps=0.25, seed=42)
    labels = [label for label, _ in instance.look_entries()]
    assert any("bright in the middle" in label for label in labels)
    assert any("25%" in label for label in labels)
    assert any("42" in label for label, _ in instance.settings_entries())


def test_the_shading_row_reflects_a_change():
    """The exact loop the reported bug broke: pick a shading, see it stick."""
    instance = app(fill_mode="banner", banner_year=2020, banner_text="HI")
    row = next(label for label, _ in instance.look_entries() if label.startswith("Shading"))
    assert "Noise" in row

    instance.config.banner_shading = "radial"
    row = next(label for label, _ in instance.look_entries() if label.startswith("Shading"))
    assert "bright in the middle" in row


def test_picking_a_shading_actually_changes_it(monkeypatch):
    """End to end through the row's own handler, with the prompt stubbed out."""
    from yapgit import cli

    instance = app(fill_mode="banner", banner_year=2020, banner_text="HI")
    monkeypatch.setattr(cli, "ask_select", lambda *args, **kwargs: "diagonal")

    handler = next(fn for label, fn in instance.look_entries() if label.startswith("Shading"))
    handler()

    assert instance.config.banner_shading == "diagonal"


def test_picking_a_font_actually_changes_it(monkeypatch):
    from yapgit import cli

    instance = app(fill_mode="banner", banner_year=2020, banner_text="HI")
    monkeypatch.setattr(cli, "ask_select", lambda *args, **kwargs: "small")

    handler = next(fn for label, fn in instance.banner_entries() if label.startswith("Font"))
    handler()

    assert instance.config.banner_font == "small"


def test_picking_a_message_style_actually_changes_it(monkeypatch):
    from yapgit import cli

    instance = app()
    monkeypatch.setattr(cli, "ask_select", lambda *args, **kwargs: "plain")

    handler = next(fn for label, fn in instance.content_entries() if label.startswith("Commit"))
    handler()

    assert instance.config.message_style == "plain"
