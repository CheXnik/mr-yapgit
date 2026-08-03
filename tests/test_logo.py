"""The banner artwork.

It is data, not code, and the one thing data like this does is rot quietly: an
escape sequence loses its ESC in a copy-paste, a row gains a character, and the
picture shears without anything raising. These pin the shape down.
"""

from __future__ import annotations

import io
import re

from rich.console import Console
from rich.text import Text

from yapgit import logo, ui

ANSI = re.compile(r"\x1b\[[0-9;]*m")


def visible(line: str) -> str:
    return ANSI.sub("", line)


def test_the_artwork_is_a_rectangle():
    assert len(logo.LINES) == logo.HEIGHT
    assert {len(visible(line)) for line in logo.LINES} == {logo.WIDTH}


def test_every_escape_is_intact():
    """A stray '[' means an ESC went missing and the row will print as text."""
    for line in logo.LINES:
        assert line.count("[") == len(ANSI.findall(line)), "an escape lost its ESC"
        assert "\x1b" in line


def test_the_artwork_is_drawing_characters_only():
    glyphs = {char for line in logo.LINES for char in visible(line)}
    assert glyphs <= set(" █▀▄▐▌■░▒▓·")


def rgb(index: int) -> tuple[int, int, int]:
    """The 6x6x6 cube xterm packs into colour indexes 16-231."""
    assert 16 <= index <= 231
    offset = index - 16
    channels = (offset // 36, offset // 6 % 6, offset % 6)
    red, green, blue = (0 if c == 0 else 55 + 40 * c for c in channels)
    return red, green, blue


def codes(lines) -> set[str]:
    """Every SGR parameter in play. ANSI has no capture group, so trim by hand."""
    return {part
            for line in lines
            for sequence in ANSI.findall(line)
            for part in sequence[2:-1].split(";")}


def test_the_repaint_leaves_the_drawing_alone():
    """Colour changed, artwork did not."""
    assert [visible(line) for line in logo.LINES] == [visible(line) for line in logo._ORIGINAL]


# The red interior, and the only thing the repaint is allowed to touch. Anything
# else — the white and grey outline, the black field, the cyan sparks — is
# whatever the artwork happens to use, so it is read off the original rather than
# listed here: a new piece of art brings its own.
FILL = {"91", "31", "41"}


def test_only_the_fill_is_repainted():
    """The outline is what gives the piece its shape — it is left exactly as drawn."""
    assert codes(logo._ORIGINAL) & FILL, "there was no fill to repaint"
    assert not codes(logo.LINES) & FILL, "the fill was left red"
    assert codes(logo.LINES) >= codes(logo._ORIGINAL) - FILL, "the outline was painted over"


def runs(line: str) -> list[tuple[str, str]]:
    """The line as (colour, glyphs) pairs, in order."""
    parts = re.split(r"\x1b\[([0-9;]*)m", line)
    return list(zip(parts[1::2], parts[2::2]))


def test_everything_outside_the_fill_is_byte_for_byte_the_original():
    """Stronger than counting codes: each run must be untouched where it stands."""
    changed = expected = 0
    for painted, original in zip(logo.LINES, logo._ORIGINAL):
        assert len(runs(painted)) == len(runs(original)), "the runs were restructured"
        for (new_colour, new_glyphs), (old_colour, old_glyphs) in zip(
            runs(painted), runs(original)
        ):
            assert new_glyphs == old_glyphs
            if FILL & set(old_colour.split(";")):
                expected += 1
                assert new_colour != old_colour, "a fill run was left red"
                changed += 1
            else:
                assert new_colour == old_colour, "a run outside the fill was repainted"
    # Counted from the original rather than written down, so new artwork does not
    # need the number edited — only that every fill run there was, moved.
    assert changed == expected > 0


def test_every_colour_it_paints_with_is_orange():
    for target in logo._ORANGE.values():
        red, green, blue = rgb(int(target.split(";")[-1]))
        assert red > blue, f"{target} is not warm"
        assert red >= green >= blue, f"{target} is not on the orange ramp"


def test_the_fill_keeps_its_own_gradient():
    """Bright red and dark red have to come out a bright and a dark orange."""
    ramp = [rgb(int(logo._ORANGE[code].split(";")[-1])) for code in ("91", "31")]
    assert ramp == sorted(ramp, reverse=True), "the fill lost its bright-to-dark order"


def test_colours_that_matched_still_match():
    """Red-on-red is a solid block; it must not split in two."""
    assert logo._ORANGE["31"].split(";")[-1] == logo._ORANGE["41"].split(";")[-1]


def test_rich_reproduces_it_character_for_character():
    """It goes through Rich rather than around it, so Rich must not alter it."""
    buffer = io.StringIO()
    console = Console(file=buffer, force_terminal=True, color_system="standard",
                      width=logo.WIDTH + 2, highlight=False)
    for line in logo.LINES:
        console.print(Text.from_ansi(line), no_wrap=True, crop=True)

    drawn = [visible(row).rstrip() for row in buffer.getvalue().rstrip("\n").split("\n")]
    assert drawn == [visible(line).rstrip() for line in logo.LINES]
    assert ANSI.search(buffer.getvalue()), "colour was dropped"


def test_it_is_only_offered_where_it_fits(monkeypatch):
    """The artwork is wider than a default terminal, so the fallback is normal."""
    class Size:
        def __init__(self, width, height):
            self.width, self.height = width, height

    for width, height, wanted in [
        (logo.WIDTH, logo.HEIGHT, True),
        (logo.WIDTH - 1, 60, False),   # would wrap
        (250, logo.HEIGHT - 1, False),  # would not fit down the screen
    ]:
        monkeypatch.setattr(type(ui.console), "size",
                            property(lambda self, w=width, h=height: Size(w, h)))
        assert ui.logo_fits() is wanted


def test_a_narrow_console_gets_the_plain_header_instead(monkeypatch):
    monkeypatch.setattr(ui, "logo_fits", lambda **_: False)
    buffer = io.StringIO()
    monkeypatch.setattr(ui, "console", Console(file=buffer, width=80, highlight=False))

    ui.banner(art=True)

    assert "Yapgit" in buffer.getvalue()
    assert "█" not in buffer.getvalue()
