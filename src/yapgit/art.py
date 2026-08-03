"""Drawing text across one year of the contribution graph.

The graph is a column per week and a row per weekday, Sunday at the top. A year
starts and ends mid-week, so its first and last columns are ragged — the cells
before January 1st and after December 31st do not exist. Painting those would
leave a chewed edge, so the canvas is the run of **complete** Sunday-to-Saturday
weeks inside the year: 51 columns in most years, 52 when the year happens to
start on a Saturday or Sunday. That is why the same banner sits at a slightly
different offset from year to year, and why the geometry is recomputed per year
rather than assumed.

Every cell in that canvas is painted, so the whole field carries colour. The
count on each cell decides its shade: GitHub buckets a day against the busiest
day of the year, so the counts are split into two bands — a dim one for the
background and a bright one for the glyphs — each with its own gradient across
the canvas.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from datetime import date, timedelta
from random import Random
from typing import Iterator

from . import fonts
from .config import Config

# Rows are weekdays, Sunday first — the order GitHub draws them in.
HEIGHT = 7
# Blank column between glyphs.
GAP = 1
# The narrowest a year's run of complete weeks can be. Text that fits here fits
# in any year, which is what the preview promises when it says "fits every year".
MIN_WEEKS = 51

FONTS: dict[str, str] = {
    "auto": "Auto — the big one when the text fits, otherwise the small one",
    "big": "Big — 7 rows tall, Latin, Cyrillic and digits",
    "small": "Small — 5 rows tall, Latin and digits, fits about half again as much",
}

SHADINGS: dict[str, str] = {
    "noise": "Noise — background speckled at random between its two tones",
    "horizontal": "Gradient across the background, left to right",
    "vertical": "Gradient across the background, top to bottom",
    "diagonal": "Gradient across the background, top-left to bottom-right",
    "radial": "Gradient across the background, bright in the middle",
    "none": "Flat — one tone behind the lettering",
}

# The only three commit counts a banner ever uses.
#
# GitHub cuts the greens at quarters of the busiest day of the year, so against
# a peak of 12 these land on shades 1, 2 and 4. Shade 3 is skipped on purpose:
# that empty step is what keeps the lettering clear of the background, and it is
# worth more than the extra tone would be. Nothing scales these — a fixed
# palette is why the picture looks the same whatever else is set.
DIM, BRIGHT, LETTER = 1, 4, 12
LEVELS = (DIM, BRIGHT, LETTER)

# Ordered-dither thresholds, so a gradient can be drawn in two tones.
_BAYER = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)


class BannerError(Exception):
    """The text cannot be drawn as configured."""


# ---------------------------------------------------------------- geometry


def year_span(year: int) -> tuple[date, int]:
    """(first Sunday of the first complete week, number of complete weeks)."""
    first = date(year, 1, 1)
    # weekday(): Monday is 0, Sunday is 6.
    start = first + timedelta(days=(6 - first.weekday()) % 7)
    last = date(year, 12, 31)
    end = last - timedelta(days=(last.weekday() - 5) % 7)
    return start, ((end - start).days + 1) // 7


def cell_date(start: date, column: int, row: int) -> date:
    return start + timedelta(days=column * 7 + row)


# ---------------------------------------------------------------- text


def normalise(text: str) -> str:
    return " ".join(text.upper().split())


def glyphs(font: str) -> dict[str, tuple[str, ...]]:
    return fonts.SMALL if font == "small" else fonts.BIG


def unsupported(text: str, font: str) -> list[str]:
    table = glyphs(font)
    return sorted({char for char in normalise(text) if char not in table})


def text_width(text: str, font: str) -> int:
    """Total columns the text occupies, gaps included."""
    table = glyphs(font)
    letters = [table[char] for char in normalise(text) if char in table]
    if not letters:
        return 0
    return sum(len(letter[0]) for letter in letters) + GAP * (len(letters) - 1)


def capacity(width: int, font: str) -> int:
    """Roughly how many average characters fit — for the 'too long' message."""
    table = glyphs(font)
    step = (5 if font != "small" else 3) + GAP
    return max(0, (width + GAP) // step) if table else 0


def choose_font(text: str, width: int, preference: str) -> str:
    """Resolve 'auto', and check the result can actually be drawn."""
    order = ["big", "small"] if preference == "auto" else [preference]
    problems: list[str] = []

    for font in order:
        missing = unsupported(text, font)
        if missing:
            problems.append(
                f"the {font} font has no glyph for {' '.join(missing)}"
                + (" — Cyrillic needs the big font" if font == "small" else "")
            )
            continue
        if text_width(text, font) > width:
            problems.append(
                f"the {font} font needs {text_width(text, font)} columns "
                f"and there are {width} — about {capacity(width, font)} characters fit"
            )
            continue
        return font

    raise BannerError("; ".join(problems) or "there is nothing to draw")


def render(text: str, font: str) -> list[list[bool]]:
    """The glyph mask, `[row][column]`, HEIGHT rows tall."""
    table = glyphs(font)
    letters = [table[char] for char in normalise(text) if char in table]
    height = len(letters[0]) if letters else HEIGHT
    # A short font is centred vertically, so a 5-row glyph sits one row clear of
    # the top and bottom edges instead of hugging them.
    top = (HEIGHT - height) // 2

    rows: list[list[bool]] = [[] for _ in range(HEIGHT)]
    for index, letter in enumerate(letters):
        if index:
            for row in rows:
                row.extend([False] * GAP)
        for offset, line in enumerate(letter):
            rows[top + offset].extend(char == "#" for char in line)
        blank = [False] * len(letter[0])
        for row in range(HEIGHT):
            if not (top <= row < top + height):
                rows[row].extend(blank)
    return rows


# ---------------------------------------------------------------- painting


def gradient(column: int, row: int, width: int, kind: str) -> float:
    """A 0.0-1.0 ramp across the canvas, used for both colour bands."""
    across = column / (width - 1) if width > 1 else 1.0
    down = row / (HEIGHT - 1)
    if kind == "horizontal":
        return across
    if kind == "vertical":
        return down
    if kind == "diagonal":
        return (across + down) / 2
    if kind == "radial":
        # 1.0 dead centre, falling off towards the corners.
        dx, dy = across - 0.5, down - 0.5
        return max(0.0, 1.0 - ((dx * dx + dy * dy) ** 0.5) / (0.5 * 2**0.5))
    return 1.0  # "none"


@dataclass(frozen=True, slots=True)
class Banner:
    year: int
    start: date  # the Sunday the canvas begins on
    weeks: int
    font: str
    text: str
    shading: str
    # [row][column], commits targeted at each cell.
    counts: tuple[tuple[int, ...], ...]

    @property
    def end(self) -> date:
        return cell_date(self.start, self.weeks - 1, HEIGHT - 1)

    @property
    def peak(self) -> int:
        return max((max(row) for row in self.counts), default=0)

    @property
    def total(self) -> int:
        return sum(sum(row) for row in self.counts)

    def cells(self) -> Iterator[tuple[date, int]]:
        """Every cell as (day, commits), in chronological order."""
        for column in range(self.weeks):
            for row in range(HEIGHT):
                yield cell_date(self.start, column, row), self.counts[row][column]


def build(config: Config, *, rng: Random | None = None) -> Banner:
    """Lay the configured text out over the configured year."""
    if config.banner_year is None:
        raise BannerError("no year chosen")
    if not normalise(config.banner_text):
        raise BannerError("no text to draw")

    start, weeks = year_span(config.banner_year)
    font = choose_font(config.banner_text, weeks, config.banner_font)
    mask = render(config.banner_text, font)

    # Centre the text; an odd remainder leans left, which reads better than
    # having the last column of a wide glyph clipped against the year's end.
    drawn = len(mask[0])
    offset = (weeks - drawn) // 2

    lit = [
        [0 <= column - offset < drawn and mask[row][column - offset] for column in range(weeks)]
        for row in range(HEIGHT)
    ]
    counts = _paint(
        lit,
        weeks,
        config.banner_shading,
        rng if rng is not None else stable_rng(config),
        gaps=max(0.0, min(1.0, config.banner_gaps)),
    )

    return Banner(
        year=config.banner_year,
        start=start,
        weeks=weeks,
        font=font,
        text=normalise(config.banner_text),
        shading=config.banner_shading,
        counts=counts,
    )


def stable_rng(config: Config) -> Random:
    """Noise that survives being asked for twice.

    The preview and the run each build the banner from scratch, so an unseeded
    `Random()` would speckle them differently and the preview would be a lie.
    Falling back to a hash of the settings — rather than `hash()`, which is
    salted per process — keeps the same picture across runs of the program,
    while still giving a different one the moment the text or year changes.
    """
    if config.seed is not None:
        return Random(config.seed)
    key = "|".join(
        str(part)
        for part in (
            normalise(config.banner_text),
            config.banner_year,
            config.banner_font,
            config.banner_gaps,
            config.banner_shading,
        )
    )
    return Random(int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:16], 16))


def _paint(
    lit: list[list[bool]],
    weeks: int,
    shading: str,
    rng: Random,
    gaps: float = 0.0,
) -> tuple[tuple[int, ...], ...]:
    """Flat lettering, and a background that is the only thing that varies.

    The letters are always LETTER, in every shading: varying them only softens
    the one thing the picture exists to show, and a fixed peak is what makes the
    shading of every other cell predictable.

    Noise rolls each background cell on its own, sharing nothing with its
    neighbours — any bias held in common, per column or otherwise, shows up as
    patches of flat colour, which reads worse than the evenness it would fix.
    """
    def background(row: int, column: int) -> int:
        if gaps and rng.random() < gaps:
            return 0
        if shading == "noise":
            return rng.choice((DIM, BRIGHT))
        if shading == "none":
            return BRIGHT
        # Two tones cannot ramp, so a gradient is dithered instead: the ramp
        # becomes the odds a cell takes the bright one, and an ordered matrix
        # decides which cells those are. Rounding to a midpoint would give a
        # hard split down the canvas; this reads as a sweep from across the room
        # while still using nothing but the two counts.
        ramp = gradient(column, row, weeks, shading)
        return BRIGHT if ramp > (_BAYER[row % 4][column % 4] + 0.5) / 16 else DIM

    return tuple(
        tuple(
            LETTER if lit[row][column] else background(row, column)
            for column in range(weeks)
        )
        for row in range(HEIGHT)
    )


def palette() -> str:
    """The three counts and the shades they land on, for the screens to quote."""
    return " · ".join(
        f"{count} commit{'' if count == 1 else 's'} = shade {shade(count, LETTER)}"
        for count in LEVELS
    )


def shade(count: int, peak: int) -> int:
    """The 0-4 shade GitHub would give a day, approximated by quarters of peak.

    GitHub's own bucketing is quartiles over the year's distribution, which
    nobody can reproduce exactly without the year's real data. Quarters of the
    busiest day are close enough to preview with, and the two count bands are
    far enough apart that the approximation cannot swap them around.
    """
    if count <= 0:
        return 0
    if peak <= 0:
        return 1
    return min(4, max(1, math.ceil(count * 4 / peak)))
