"""The banner: year geometry, glyph layout, and the two colour bands."""

from __future__ import annotations

from datetime import timedelta
from random import Random
from statistics import mean, pvariance

import pytest

from yapgit import art, fonts
from yapgit.art import BannerError
from yapgit.config import Config

YEARS = range(2015, 2036)


def config(**overrides) -> Config:
    base = dict(
        repo_path="/tmp/whatever",
        fill_mode="banner",
        banner_text="HI",
        banner_year=2020,
        banner_shading="noise",
    )
    base.update(overrides)
    return Config(**base)


# ---------------------------------------------------------------- the fonts


@pytest.mark.parametrize("table,height", [(fonts.BIG, 7), (fonts.SMALL, 5)])
def test_every_glyph_is_a_well_formed_rectangle(table, height):
    """One typo in the font data would silently mangle a letter."""
    for char, rows in table.items():
        assert len(rows) == height, f"{char!r} is {len(rows)} rows"
        assert len({len(row) for row in rows}) == 1, f"{char!r} has ragged rows"
        assert set("".join(rows)) <= {"#", "."}, f"{char!r} has stray characters"
        assert len(rows[0]) >= 1


def test_the_big_font_covers_latin_cyrillic_and_digits():
    for char in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789":
        assert char in fonts.BIG
    for char in "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ":
        assert char in fonts.BIG


def test_the_small_font_is_latin_only():
    assert "Ж" not in fonts.SMALL
    assert art.unsupported("ПРИВЕТ", "small")
    assert not art.unsupported("PRIVET", "small")


# ---------------------------------------------------------------- geometry


@pytest.mark.parametrize("year", YEARS)
def test_the_canvas_is_whole_weeks_inside_the_year(year):
    """Part-weeks are what GitHub draws ragged, so they are left out."""
    start, weeks = art.year_span(year)
    end = art.cell_date(start, weeks - 1, art.HEIGHT - 1)

    assert start.weekday() == 6  # Sunday
    assert end.weekday() == 5  # Saturday
    assert start.year == end.year == year
    assert (start - timedelta(days=1)).year == year - 1 or start.day <= 7
    assert (end + timedelta(days=7)).year == year + 1


@pytest.mark.parametrize("year", YEARS)
def test_a_year_is_always_51_or_52_columns(year):
    """51 is the guarantee the layout code leans on; 52 happens, fewer never."""
    assert art.year_span(year)[1] in (art.MIN_WEEKS, art.MIN_WEEKS + 1)


@pytest.mark.parametrize("year", YEARS)
def test_the_canvas_moves_with_the_year(year):
    """January 1st lands on a different weekday each year, so the grid shifts."""
    start, weeks = art.year_span(year)
    assert art.cell_date(start, 0, 0) == start
    assert len(list(art.build(config(banner_year=year)).cells())) == weeks * art.HEIGHT


def test_cells_are_chronological_and_cover_the_canvas_exactly():
    banner = art.build(config(banner_year=2021))
    days = [day for day, _ in banner.cells()]
    assert days == sorted(days)
    assert len(days) == len(set(days)) == banner.weeks * art.HEIGHT
    assert days[0] == banner.start and days[-1] == banner.end


# ---------------------------------------------------------------- fitting


def test_text_is_centred_on_the_canvas():
    banner = art.build(config(banner_text="X", banner_shading="none"))
    lit_columns = [
        column
        for column in range(banner.weeks)
        if any(banner.counts[row][column] > banner.peak // 2 for row in range(art.HEIGHT))
    ]
    left = lit_columns[0]
    right = banner.weeks - 1 - lit_columns[-1]
    assert abs(left - right) <= 1


def test_lowercase_and_spacing_are_normalised():
    assert art.normalise("  hello   world ") == "HELLO WORLD"


def test_auto_falls_back_to_the_small_font_when_the_big_one_will_not_fit():
    assert art.build(config(banner_text="CHEXNIK")).font == "big"
    assert art.build(config(banner_text="HELLO WORLD!")).font == "small"


def test_text_that_fits_no_font_is_refused_with_both_reasons():
    with pytest.raises(BannerError) as caught:
        art.build(config(banner_text="A MUCH LONGER BANNER THAN FITS"))
    assert "big font" in str(caught.value) and "small font" in str(caught.value)


def test_cyrillic_in_the_small_font_says_which_font_to_use():
    with pytest.raises(BannerError, match="Cyrillic needs the big font"):
        art.build(config(banner_text="ПРИВЕТ ВСЕМ ЛЮДЯМ", banner_font="small"))


def test_an_unsupported_character_is_named():
    with pytest.raises(BannerError, match="§"):
        art.build(config(banner_text="A§B"))


def test_empty_text_and_missing_year_are_refused():
    with pytest.raises(BannerError, match="no text"):
        art.build(config(banner_text="   "))
    with pytest.raises(BannerError, match="no year"):
        art.build(config(banner_year=None))


def test_a_rendered_mask_matches_its_measured_width():
    for text in ("HI", "CHEXNIK", "ПРИВЕТ", "A B"):
        assert len(art.render(text, "big")[0]) == art.text_width(text, "big")


def test_a_short_font_is_centred_vertically():
    rows = art.render("HELLO", "small")
    assert not any(rows[0]) and not any(rows[art.HEIGHT - 1])
    assert any(rows[3])


# ---------------------------------------------------------------- colour


@pytest.mark.parametrize("shading", list(art.SHADINGS))
def test_the_whole_field_is_painted(shading):
    """Every cell carries at least one commit — no holes in the background."""
    banner = art.build(config(banner_shading=shading))
    assert all(count >= 1 for _, count in banner.cells())


@pytest.mark.parametrize("shading", list(art.SHADINGS))
def test_the_lettering_always_outranks_the_background(shading):
    """No background cell may ever reach a letter's shade."""
    banner = art.build(config(banner_shading=shading))
    lit, background = split(banner)

    assert min(lit) > max(background)
    assert (min(art.shade(count, banner.peak) for count in lit)
            > max(art.shade(count, banner.peak) for count in background))


@pytest.mark.parametrize("shading", list(art.SHADINGS))
def test_only_three_counts_are_ever_used(shading):
    """The whole palette: 12 on a letter, 4 or 1 on the background."""
    banner = art.build(config(banner_shading=shading))
    assert art.LEVELS == (1, 4, 12)
    assert set(count for _, count in banner.cells()) <= set(art.LEVELS)


def test_the_lettering_is_always_the_same_count():
    for shading in art.SHADINGS:
        lit, _ = split(art.build(config(banner_shading=shading)))
        assert set(lit) == {art.LETTER}


def test_the_third_shade_is_deliberately_skipped():
    """1, 4 and 12 land on shades 1, 2 and 4 — the gap is what makes text read."""
    assert [art.shade(count, art.LETTER) for count in art.LEVELS] == [1, 2, 4]


@pytest.mark.parametrize("shading", list(art.SHADINGS))
def test_the_brightest_cell_hits_the_intensity_exactly(shading):
    """GitHub scales the year against its busiest day, so the peak must land."""
    banner = art.build(config(banner_shading=shading))
    assert banner.peak == 12


def test_flat_shading_means_two_solid_tones():
    banner = art.build(config(banner_shading="none"))
    assert {count for _, count in banner.cells()} == {art.BRIGHT, art.LETTER}


# ---------------------------------------------------------------- noise


def split(banner) -> tuple[list[int], list[int]]:
    """(letter counts, background counts) for a built banner."""
    mask = art.render(banner.text, banner.font)
    offset = (banner.weeks - len(mask[0])) // 2
    lit, background = [], []
    for row in range(art.HEIGHT):
        for column in range(banner.weeks):
            index = column - offset
            target = lit if 0 <= index < len(mask[0]) and mask[row][index] else background
            target.append(banner.counts[row][column])
    return lit, background


def test_noise_leaves_the_lettering_perfectly_flat():
    """Varying the letters only softens the one thing the picture is for."""
    banner = art.build(config(banner_text="CHEXNIK"))
    lit, _ = split(banner)
    assert set(lit) == {12}
    assert {art.shade(count, banner.peak) for count in lit} == {4}


def test_noise_speckles_the_background_across_every_shade_it_has():
    banner = art.build(config(banner_text="CHEXNIK"))
    _, background = split(banner)
    assert {art.shade(count, banner.peak) for count in background} == {1, 2}
    assert set(background) == {art.DIM, art.BRIGHT}


def test_noise_is_not_a_gradient():
    """Neighbours should differ all over, not drift smoothly in one direction."""
    banner = art.build(config(banner_text="CHEXNIK"))
    changes = sum(
        banner.counts[row][column] != banner.counts[row][column + 1]
        for row in range(art.HEIGHT)
        for column in range(banner.weeks - 1)
    )
    assert changes > banner.weeks * art.HEIGHT * 0.5


def biggest_patch(grid: list[list[int]]) -> int:
    """Area of the largest solid rectangle of one value."""
    rows, columns = len(grid), len(grid[0])
    best = 0
    for top in range(rows):
        for bottom in range(top, rows):
            run = 0
            for column in range(columns):
                stack = [grid[row][column] for row in range(top, bottom + 1)]
                if len(set(stack)) == 1 and (column and stack[0] == grid[top][column - 1]):
                    run += 1
                elif len(set(stack)) == 1:
                    run = 1
                else:
                    run = 0
                best = max(best, run * (bottom - top + 1))
    return best


def test_the_background_never_clumps_into_a_patch_of_one_colour():
    """The complaint this replaced: whole 7-by-4 blocks coming out one shade.

    Short text, so most of the canvas is background and the measurement is not
    taken from a handful of columns. Over 400 fields this wide, independent
    draws average a patch of 10 and reach 14 at the 95th percentile, while the
    column-biased noise this replaced averaged 16 — hence the bar at 15.
    """
    banner = art.build(config(banner_text="HI"))
    mask = art.render(banner.text, banner.font)
    offset = (banner.weeks - len(mask[0])) // 2

    # Columns clear of the lettering, as shades so a patch means a visible one.
    columns = [
        [art.shade(banner.counts[row][column], banner.peak) for row in range(art.HEIGHT)]
        for column in range(banner.weeks)
        if not any(0 <= column - offset < len(mask[0]) and mask[row][column - offset]
                   for row in range(art.HEIGHT))
    ]
    grid = [[column[row] for column in columns] for row in range(art.HEIGHT)]
    assert biggest_patch(grid) < 15, "the background has a solid block in it"


def test_the_background_holds_no_bias_between_neighbouring_days():
    """Anything shared within a column is what makes patches in the first place.

    Measured against independent draws rather than a chosen number: days in one
    week must be no more alike than days picked anywhere in the field.
    """
    banner = art.build(config(banner_text="CHEXNIK"))
    mask = art.render(banner.text, banner.font)
    offset = (banner.weeks - len(mask[0])) // 2

    columns = [
        [banner.counts[row][column] for row in range(art.HEIGHT)]
        for column in range(banner.weeks)
        if not any(0 <= column - offset < len(mask[0]) and mask[row][column - offset]
                   for row in range(art.HEIGHT))
    ]
    within = mean(pvariance(column) for column in columns)
    overall = pvariance([count for column in columns for count in column])

    flat = Random(0)
    scattered = [[flat.choice((art.DIM, art.BRIGHT)) for _ in range(art.HEIGHT)]
                 for _ in columns]
    baseline = (mean(pvariance(column) for column in scattered)
                / pvariance([count for column in scattered for count in column]))

    assert within / overall > baseline * 0.9, "weeks are more uniform than pure static"


# ---------------------------------------------------------------- empty days


def test_gaps_empty_only_background_cells():
    settings = config(banner_text="CHEXNIK", banner_gaps=0.3)
    banner = art.build(settings)
    mask = art.render(banner.text, banner.font)
    offset = (banner.weeks - len(mask[0])) // 2

    empty = 0
    for row in range(art.HEIGHT):
        for column in range(banner.weeks):
            index = column - offset
            if banner.counts[row][column] == 0:
                empty += 1
                assert not (0 <= index < len(mask[0]) and mask[row][index]), "a letter went blank"
    assert empty > 0


def test_gaps_bring_in_the_one_tone_the_greens_cannot():
    """Blank, the two background greens, and the lettering. Shade 3 stays unused."""
    banner = art.build(config(banner_text="CHEXNIK", banner_gaps=0.25))
    assert {art.shade(count, banner.peak) for _, count in banner.cells()} == {0, 1, 2, 4}


def test_no_gaps_still_paints_every_cell():
    banner = art.build(config(banner_text="CHEXNIK", banner_gaps=0.0))
    assert all(count >= 1 for _, count in banner.cells())


def test_more_gaps_means_fewer_commits():
    counts = [
        art.build(config(banner_text="CHEXNIK", banner_gaps=share)).total
        for share in (0.0, 0.2, 0.4)
    ]
    assert counts == sorted(counts, reverse=True)


def test_gaps_change_the_picture_they_are_hashed_into():
    assert (art.build(config(banner_gaps=0.0)).counts
            != art.build(config(banner_gaps=0.2)).counts)


def test_gaps_apply_to_any_shading():
    """Blank cells are a background tone, not a noise trick."""
    banner = art.build(config(banner_shading="diagonal", banner_gaps=0.5))
    assert any(count == 0 for _, count in banner.cells())
    assert set(count for _, count in banner.cells()) <= {0, *art.LEVELS}


def test_the_peak_survives_a_heavy_scatter():
    banner = art.build(config(banner_text="HI", banner_gaps=0.9))
    assert banner.peak == 12


def test_the_same_settings_always_speckle_the_same_way():
    """The preview builds the banner separately from the run — they must agree."""
    first = art.build(config(banner_text="CHEXNIK"))
    second = art.build(config(banner_text="CHEXNIK"))
    assert first.counts == second.counts


def test_different_settings_speckle_differently():
    assert art.build(config()).counts != art.build(config(banner_year=2021)).counts
    assert art.build(config()).counts != art.build(config(banner_text="HO")).counts


def test_a_seed_pins_the_noise():
    assert art.build(config(seed=5)).counts == art.build(config(seed=5)).counts
    assert art.build(config(seed=5)).counts != art.build(config(seed=6)).counts



def test_shade_buckets_into_githubs_five_levels():
    assert art.shade(0, 12) == 0
    assert [art.shade(n, 12) for n in (1, 3, 4, 6, 7, 9, 10, 12)] == [1, 1, 2, 2, 3, 3, 4, 4]
    assert art.shade(99, 12) == 4  # a busier day elsewhere cannot push it past 4


def test_the_total_is_what_the_picture_costs():
    banner = art.build(config(banner_text="HI"))
    assert banner.total == sum(count for _, count in banner.cells())
    assert banner.total > banner.weeks * art.HEIGHT  # every cell, most above 1
