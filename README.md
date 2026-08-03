# Yapgit

Interactive CLI that fills a git repository with back-dated commits: it writes
real content into a file you choose, commits it at a past timestamp, and repeats
that across a date range at a random number of commits per day.

Built on `questionary` and `rich`. **No command-line flags** — everything is a
menu. **Nothing is ever pushed.** The commits sit on your current branch until
you push them yourself.

## Run it

```
uv run mr-yapgit
```

Config and the run journal live under `.yapgit/` **next to this
pyproject.toml**, not in whatever directory you launched from, so settings
persist and "Remove generated commits" still knows what it made. Set
`YAPGIT_HOME` to relocate it. The target repository receives commits and
nothing else — no state files are written there.

## How it works

1. **Choose project folder** — any git repository. Offers `git init` if it isn't one.
2. **Fill mode** — a date range, or text drawn across one year of the graph.
3. Mode settings — see below.
4. **What gets written** — content mode, target path, commit message style.
5. **Preview the plan** — the picture, or commits per month and the first days in detail. Nothing is written.
6. **Generate commits** — writes, commits, and stops. Then `git push` yourself.

The menu redraws in place, so the screen always shows the current state rather
than a scrollback of every menu you have been through. Screens that report
something wait for a keypress before going back.

The logo is drawn at startup and on the home screen. It is 187 columns wide, so
on anything narrower — or with too little height left for the menu under it —
the plain one-line header is used instead. It is stored as raw ANSI and printed
through Rich, which reproduces it character for character; the tests check that,
and that no escape has lost its ESC byte in a copy-paste.

**Only the fill inside the letters is repainted.** The white and grey outline is
what gives the piece its shape, the black is the field it sits on, and the few
cyan sparks are a deliberate cool accent — all three are left exactly as drawn.
The red interior becomes orange, keeping its own bright-to-dark gradient; orange
has no slot in the sixteen colours the piece was drawn in, hence the move to
256-colour.

The repaint is a mapping table rather than hand-editing, so the original stays in
the file next to the thing that changed it. A test walks both versions run by run
and requires every run outside the fill to be byte-for-byte the original — which
is what catches a repaint creeping back onto the outline.

## Year banner

Pick a year and type some text, and it is drawn across that year's contribution
graph in commits.

```
Text       ЧЕКНИК
Year       2020  (51 full weeks, 2020-01-05 → 2020-12-26)
Font       Auto
Commits    12 on a letter, 4 or 1 on the background  (noise)
```

The canvas is **7 rows by 51 columns**, and the preview draws it in GitHub's own
shades before anything is committed.

### Why the canvas moves every year

A year does not start on a Sunday, so its first and last columns are part-weeks:
GitHub simply has no cell for the days before January 1st. Painting into them
leaves a chewed edge. So the canvas is the run of **complete Sunday-to-Saturday
weeks** inside the year, recomputed per year — 51 columns in most years, 52 when
the year starts on a Saturday or Sunday, and never fewer.

| Year | Canvas | Columns |
|---|---|---|
| 2020 | 2020-01-05 → 2020-12-26 | 51 |
| 2021 | 2021-01-03 → 2021-12-25 | 51 |
| 2022 | 2022-01-02 → 2022-12-31 | 52 |
| 2023 | 2023-01-01 → 2023-12-30 | 52 |

### Colour

The whole picture uses **three commit counts and nothing else**:

| Commits | Shade | Where |
|---|---|---|
| 12 | 4 — brightest green | every letter cell, always |
| 4 | 2 | background |
| 1 | 1 | background |

**Shade 3 is skipped on purpose.** GitHub cuts the greens at quarters of the
busiest day of the year, so 12 lands on 4, 4 lands on 2 and 1 lands on 1 — and
the empty step in between is what keeps the lettering clear of the background.
An extra background tone would be worth less than that gap.

Nothing scales these. A fixed palette is why the picture comes out the same
whatever else is set, and why the letters can never drift into the background's
range.

**Shading** decides which of the two background tones a cell gets:

| | |
|---|---|
| **Noise** *(default)* | Each background cell rolled on its own, 4 or 1. |
| Gradient | Left-to-right, top-to-bottom, diagonal or radial. |
| Flat | The brighter tone everywhere. |

Two tones cannot ramp, so a gradient is **dithered**: the ramp becomes the odds
a cell takes the bright tone and an ordered matrix decides which cells those are.
Rounding at a midpoint would give a hard split down the canvas; this reads as a
sweep while still using nothing but the two counts.

**Noise does not touch the letters.** Only the background varies, in every
shading — varying the letters would soften the one thing the picture exists to
show.

**The background is rolled per cell, with nothing shared between neighbours.**
That matters more than it sounds. An earlier version gave each week its own bias
so that busy and quiet weeks would emerge — and the result was patches of flat
colour, whole blocks of one shade, which reads far worse than the evenness it was
meant to fix. Any bias held in common clumps. So each day is drawn on its own,
and the tests check both halves of that: days in one week are no more alike than
days picked anywhere in the field, and the largest solid patch of one shade stays
in the range independent draws produce.

The picture is the same every time you look at it. Nothing here calls an unseeded
random: with no plan seed set, the noise is derived from a hash of the text,
year, font, shading and empty-day share, so the preview shows what the run will
make, and changing any of those gives a fresh speckle.

### Empty days

The one tone the greens cannot give the background is a blank cell. **Empty days
in the background** is that last lever:

| Setting | Look |
|---|---|
| 0% *(default)* | Every cell painted |
| 15–30% | Lived-in: gaps scattered through the background |
| 50%+ | Sparse, and the lettering starts to float |

Letters are never emptied, whatever the setting.

### What it costs

A full year is roughly **1,850 commits**, about two minutes. Empty days cut it a
little — 20% blank saves around 90. There is nothing else to tune: the counts are
fixed, so the price is too.

### Fonts

| Font | Height | Covers | Fits |
|---|---|---|---|
| Big | 7 rows | Latin, Cyrillic, digits, punctuation | ~8 characters |
| Small | 5 rows | Latin, digits, punctuation | ~13 characters |

`Auto` uses the big font and drops to the small one when the text will not fit.
Glyph widths vary, so narrow letters cost fewer columns. Text is centred, upper-cased
automatically, and the menu says immediately when it has stopped fitting rather
than waiting until you try to generate.

### Existing commits in that year

Days already carrying commits are **topped up to the target, not added to**, so
an interrupted run finishes by rerunning it and a second run is a no-op. If a day
inside the canvas already has more commits than the brightest cell aims for, the
run says so — GitHub would scale the whole year against it and wash the picture
out. Commits sitting in that year but outside the canvas are flagged too, since
they show up as stray squares beside the picture.

## Date range mode

1. **Set date range** — presets (last 30/90 days, 6 months, a year) or exact dates.
2. **Set commits per day** — a min and a max; each active day rolls a random count in between.
3. **Rhythm & hours** — how many days to skip, whether weekends count, and the hours of day commits fall in.

## Settings

| Setting | Default | What it does |
|---|---|---|
| Commits per day | 1–4 | Random count per active day *(range mode)* |
| Days off | 20% | Chance a day is skipped entirely *(range mode)* |
| Skip weekends | off | Drop Saturdays and Sundays *(range mode)* |
| Leave days that already have commits | on | Rerunning tops up gaps instead of doubling *(range mode)* |
| Shading | noise | Noise, a gradient, or flat *(banner mode)* |
| Empty days | 0% | Share of background days left blank *(banner mode)* |
| Hours | 10:00–22:00 | Window the timestamps are drawn from |
| Plan seed | none | Set one and the preview reproduces exactly |
| Skip hooks | on | `--no-verify`, so a project's linter hooks don't fail the run |
| Commit author | git's own | Override name/email per run |

In range mode, a flat wall of activity is the thing that reads as machine-made,
which is why days off, a per-day random count and a random time of day are all on
by default.

## What gets written

Three modes, each confined to the one file or folder you point it at. Nothing
else in the repository is ever touched.

| Mode | Target | Each commit |
|---|---|---|
| **Activity log** (default) | `ACTIVITY.md` | Appends one dated bullet |
| **Daily notes** | `journal/` | Appends to `journal/YYYY-MM-DD.md` |
| **Scratch code** | `scratch/` | Appends a small function to a Python module, occasionally starting a new one |

Commit messages come from a phrase bank, in conventional-commit style
(`chore: tidy up the retry loop`) or as plain sentences. The line written into
the file and the commit message are built from the same phrase, so they agree.

## Dates

Both `GIT_AUTHOR_DATE` and `GIT_COMMITTER_DATE` are set. Faking only the first
is the common mistake: contribution graphs read the author date, but `git log`
sorts by the committer one, so the history looks obviously stitched together
locally. Timestamps carry the local UTC offset that was actually in force on
that date, so a range spanning a DST switch still lands where you meant.

## Safety

The target repository is presumably a real project, so:

- Commits use an explicit pathspec, so **work you already had staged is never
  swept into a generated commit**.
- The target path must stay inside the project, and cannot be `.git` or the
  project root.
- A detached HEAD, a missing commit identity, or an already-dirty index stops a
  run before anything is written.
- Every run is journalled — repository, branch, the sha it started from, and
  every commit made. The journal is keyed by the resolved repository path, so a
  symlinked parent cannot hide a run from the undo screen.

### Starting over

**Remove generated commits** takes back either the last run or **everything the
tool has made in that repository**, in one reset. That is how you redraw: wipe,
change the settings, generate again.

It exists because commits can only be added to a day, never removed. Rerunning a
banner tops days up to their target, so a second run with dimmer settings changes
nothing at all, and a second run with a *different* picture leaves you a blend of
both. Generate says so when it spots cells already busier than the new picture
wants, and points here.

The wipe walks the runs backwards while each one ends exactly where the next
began, and **stops at the first gap**. A gap means commits that are not ours sit
in between — your own work — and a reset past them would take those too, so
anything older than the gap is left alone and the screen says how many runs that
was. It also refuses outright if HEAD has moved since the last run, or if the
working tree is dirty.

If the repository had no commits at all before the first run, wiping empties the
branch and leaves the generated files on disk as untracked — it says so.

This is local. If you already pushed, the remote keeps the commits until you
force-push.

## Tests

```
uv run pytest
```

Covers the scheduler (ranges, weekends, per-day counts, time windows, seeded
reproducibility), the banner (year geometry across two decades, glyph layout,
font fallback, that the two colour bands never blur into each other at any
shading, that only the three palette counts are ever used, that the lettering is
always flat while the background neither clumps into patches nor holds any bias
between neighbouring days — measured against independent draws, not a magic
number — and that empty days never eat a letter), the fonts themselves (every glyph a well-formed
rectangle), the logo (a rectangle, intact escapes, drawing characters only, and
that it is offered only where it fits), the content writers (including that
scratch code always compiles and
never reuses a function name), and the full commit loop against real throwaway
repositories — dates, pathspec isolation, hooks, top-up reruns, wiping several
runs at once, stopping that wipe at commits that are not ours, and finding a run
again however the path was spelled.

## Speed

Every commit is its own `git` invocation, so throughput is bounded by process
spawn: about 18 commits a second, or roughly two minutes for a year banner. The obvious costs are already gone — `git add` runs only for paths
git does not yet know, the sha is read once per run rather than once per commit,
and `gc.auto` is off so git cannot decide to repack partway through.
