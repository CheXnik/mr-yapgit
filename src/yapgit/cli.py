"""The interactive shell. No command-line flags — everything is a menu."""

from __future__ import annotations

import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from random import Random
from typing import Callable

from rich.panel import Panel
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeRemainingColumn,
)
from rich.table import Table

from . import art, journal, plan as planning, repo, runner
from .art import Banner, BannerError
from .config import Config, app_dir
from .content import DEFAULT_PATHS, MESSAGE_STYLES, MODES, PATH_KIND, path_problem
from .plan import Plan
from .ui import (
    Choice,
    NoTerminal,
    UserQuit,
    ask_checkbox,
    ask_confirm,
    ask_int,
    ask_path,
    ask_percent,
    ask_select,
    ask_text,
    banner,
    clear,
    console,
    error,
    info,
    pause,
    rule,
    success,
    terminal_available,
    warn,
)

# Sentinel for "Back" entries. A plain None would be indistinguishable from the
# None that questionary returns when a prompt is cancelled.
_BACK = object()

_MONTH_BAR_WIDTH = 28

# GitHub's dark-theme contribution shades, 0 through 4.
_SHADES = ("#161b22", "#0e4429", "#006d32", "#26a641", "#39d353")

FILL_MODES: dict[str, str] = {
    "range": "Date range — random commits across a span of days",
    "banner": "Year banner — text drawn across one year of the graph",
}

# Screens whose output has to survive until the user has read it.
_HOLDS_SCREEN = frozenset({"project", "preview", "generate", "undo"})

# Rows the home screen needs under the header: the status panel at its tallest,
# every menu entry, and the prompt.
_MENU_ROWS = 26


class App:
    def __init__(self) -> None:
        self.config = Config.load()
        self.state: repo.RepoState | None = None
        # Feedback that has to outlive the redraw it triggered: a sub-menu
        # clears the screen on every pass, so a line printed after a change
        # would be wiped before it could be read.
        self._notices: list[str] = []

    def _screen(self, title: str) -> None:
        """Redraw a screen from scratch, carrying any pending feedback onto it."""
        clear()
        banner()
        rule(title)
        for notice in self._notices:
            console.print(notice)
        self._notices.clear()

    def _submenu(self, title: str, entries: list[tuple[str, Callable[[], None]]]) -> bool:
        """One pass of a settings screen. False once the user picks Back.

        Each row carries the function that handles it, rather than a string that
        something else has to match: a renamed entry cannot then quietly stop
        doing anything, which is exactly what a stale `elif` once caused here.
        """
        self._screen(title)
        picked = ask_select(
            "Adjust which knob?",
            [Choice(label, value=handler) for label, handler in entries]
            + [Choice("Back", value=_BACK)],
        )
        if picked is _BACK:
            return False
        picked()
        self.config.save()
        return True

    def _note(self, message: str) -> None:
        self._notices.append(f"[cyan]›[/cyan] {message}")

    def _note_warning(self, message: str) -> None:
        self._notices.append(f"[yellow]![/yellow] {message}")

    # ------------------------------------------------------------------ lifecycle

    def start(self) -> None:
        # The menu redraws the banner on every pass, so the only thing worth
        # saying up front is that a saved project has gone missing.
        clear()
        banner(art=True)
        if self.config.repo_path:
            self._refresh(quiet=False)
            if self.state is None:
                pause("Press any key to continue…")

    def _refresh(self, *, quiet: bool = True) -> None:
        """Re-read the repository. A stale path is reported, not fatal."""
        root = self.config.repo
        if root is None:
            self.state = None
            return
        try:
            self.state = repo.state(repo.toplevel(root))
        except repo.GitError as exc:
            self.state = None
            if not quiet:
                warn(f"Saved project folder is unusable: {exc}")
            return
        if not quiet:
            info(
                f"Project: [bold]{self.state.root}[/bold] "
                f"({self.state.branch or 'detached HEAD'}, {self.state.total_commits} commits)"
            )

    # ------------------------------------------------------------------ main loop

    def loop(self) -> None:
        while True:
            try:
                action = self._main_menu()
            except UserQuit:
                if self._confirm_quit():
                    return
                continue

            # Sub-menus keep their own output on screen until the user backs
            # out of them. Screens that report a result, and any error, have to
            # be held deliberately — the next pass through the menu clears.
            held = False
            try:
                if action == "quit":
                    if self._confirm_quit():
                        return
                else:
                    self.actions()[action]()
            except UserQuit:
                info("Cancelled — back to the menu.")
            except (repo.GitError, BannerError) as exc:
                error(str(exc))
                held = True
            except OSError as exc:
                error(f"Filesystem error: {exc}")
                held = True

            if held or action in _HOLDS_SCREEN:
                pause()

    def _confirm_quit(self) -> bool:
        try:
            return ask_confirm("Quit Yapgit?", default=True)
        except UserQuit:
            return True

    # ------------------------------------------------------------------ status

    def _status_panel(self) -> Panel:
        """Current state, rendered by Rich where it can be laid out properly.

        Keeping this out of the menu is deliberate: questionary draws one line
        per choice with no wrapping, so state crammed into a label just runs off
        the edge.
        """
        grid = Table.grid(padding=(0, 2))
        grid.add_column(style="yellow", no_wrap=True)
        grid.add_column()

        unset = "[dim]not set[/dim]"

        if self.state is not None:
            branch = self.state.branch or "[red]detached HEAD[/red]"
            count = self.state.total_commits
            project = (
                f"{self.state.root}  "
                f"[dim]({branch}, {count} commit{'' if count == 1 else 's'})[/dim]"
            )
        elif self.config.repo_path:
            project = f"{self.config.repo_path}  [red](unusable)[/red]"
        else:
            project = unset
        grid.add_row("Project", project)
        grid.add_row("Mode", FILL_MODES[self.config.fill_mode].split(" — ")[0])

        if self.config.banner_mode:
            self._banner_rows(grid, unset)
        else:
            self._range_rows(grid, unset)

        grid.add_row("Hours", f"{self.config.hour_from:02d}:00 – {self.config.hour_to:02d}:00")
        grid.add_row(
            "Writes",
            f"{MODES[self.config.content_mode].split(' — ')[0]}  [dim]→ {self.config.content_path}[/dim]",
        )
        grid.add_row("Messages", MESSAGE_STYLES[self.config.message_style].split(" — ")[0])
        if self.config.seed is not None:
            grid.add_row("Seed", f"{self.config.seed}  [dim](plan is reproducible)[/dim]")

        # expand=False keeps the box tight around its contents instead of
        # stretching across a wide terminal.
        return Panel(grid, title="Current setup", title_align="left",
                     border_style="yellow", padding=(0, 1), expand=False)

    def _range_rows(self, grid: Table, unset: str) -> None:
        span = self.config.span()
        if span:
            start, end = span
            days = (end - start).days + 1
            grid.add_row("Dates", f"{start} → {end}  [dim]({days} days)[/dim]")
        elif self.config.date_from or self.config.date_to:
            grid.add_row("Dates", f"[red]{self.config.date_from} → {self.config.date_to}[/red]")
        else:
            grid.add_row("Dates", unset)

        low, high = self.config.commits_min, self.config.commits_max
        rate = f"{low}" if low == high else f"{low}–{high}"
        grid.add_row("Commits/day", f"{rate}  [dim](random per day)[/dim]")

        quiet = [f"{round(self.config.rest_day_chance * 100)}% days off"]
        quiet.append("weekends skipped" if self.config.skip_weekends else "weekends included")
        if self.config.skip_days_with_commits:
            quiet.append("days with commits left alone")
        grid.add_row("Rhythm", "[dim] · [/dim]".join(quiet))

    def _banner_rows(self, grid: Table, unset: str) -> None:
        year = self.config.banner_year
        if year is None:
            grid.add_row("Year", unset)
        else:
            start, weeks = art.year_span(year)
            grid.add_row(
                "Year",
                f"{year}  [dim]({weeks} full weeks, {start} → "
                f"{art.cell_date(start, weeks - 1, art.HEIGHT - 1)})[/dim]",
            )

        text = self.config.banner_text.strip()
        grid.add_row("Text", f"[bold]{art.normalise(text)}[/bold]" if text else unset)
        grid.add_row("Font", art.FONTS[self.config.banner_font].split(" — ")[0])
        look = [art.SHADINGS[self.config.banner_shading].split(" — ")[0].lower()]
        if self.config.banner_gaps:
            look.append(f"{round(self.config.banner_gaps * 100)}% empty days")
        grid.add_row(
            "Commits",
            f"{art.LETTER} on a letter, {art.BRIGHT} or {art.DIM} on the background  "
            f"[dim]({', '.join(look)})[/dim]",
        )

    def actions(self) -> dict[str, Callable[[], None]]:
        """Every main-menu value and what it runs.

        Menu and dispatch are built from one table, so a value can never end up
        pointing at nothing. `test_menu_entries_all_have_handlers` holds the two
        together for the entries this dict does not itself produce.
        """
        return {
            "project": self._choose_project,
            "mode": self._choose_mode_of_fill,
            "dates": self._choose_dates,
            "rate": self._choose_rate,
            "schedule": self._choose_schedule,
            "banner": self._choose_banner,
            "look": self._choose_look,
            "content": self._choose_content,
            "preview": self._preview,
            "generate": self._generate,
            "undo": self._undo,
            "settings": self._settings,
        }

    def _main_menu(self) -> str:
        clear()
        # The menu and the status panel need the rest of the screen, so the
        # artwork only appears where there is height to spare for both.
        banner(art=True, rows_to_spare=_MENU_ROWS)
        console.print(self._status_panel())
        for notice in self._notices:
            console.print(notice)
        self._notices.clear()
        return ask_select("Main menu", self.main_menu_choices())

    def main_menu_choices(self) -> list[Choice]:
        problems = self.config.problems()
        blocked = "; ".join(problems) if problems else None

        runs = [run for run in journal.load(self.state.root) if run.entries] if self.state else []
        undo_label = "Remove generated commits"
        if runs:
            made = sum(run.commits for run in runs)
            over = f" over {len(runs)} runs" if len(runs) > 1 else ""
            undo_label += f"   ({made} commits{over})"

        # The two modes need entirely different settings, so the menu shows one
        # set or the other rather than greying half of itself out.
        specific = (
            [
                Choice("Banner text & year", value="banner"),
                Choice("Look", value="look"),
            ]
            if self.config.banner_mode
            else [
                Choice("Set date range", value="dates"),
                Choice("Set commits per day", value="rate"),
                Choice("Rhythm & hours", value="schedule"),
            ]
        )

        return [
            Choice("Choose project folder", value="project"),
            Choice(f"Fill mode: {FILL_MODES[self.config.fill_mode]}", value="mode"),
            *specific,
            Choice("What gets written", value="content"),
            Choice("Preview the plan", value="preview", disabled=blocked),
            Choice("Generate commits", value="generate", disabled=blocked),
            Choice(undo_label, value="undo",
                   disabled=None if runs else "nothing generated here yet"),
            Choice("Settings", value="settings"),
            Choice("Quit", value="quit"),
        ]

    # ------------------------------------------------------------------ project

    def _choose_project(self) -> None:
        self._screen("Project folder")
        console.print(
            "  [dim]The repository that receives the commits. Nothing is pushed —\n"
            "  the commits sit on the current branch until you push them yourself.[/dim]"
        )

        raw = ask_path("Path to the project:", default=self.config.repo_path or str(Path.cwd()))
        if not raw:
            return
        target = Path(raw).expanduser()
        if not target.is_absolute():
            target = (Path.cwd() / target).resolve()

        if not target.exists():
            if not ask_confirm(f"{target} does not exist. Create it?", default=False):
                return
            target.mkdir(parents=True, exist_ok=True)
        elif not target.is_dir():
            error(f"{target} is a file, not a folder.")
            return

        try:
            root = repo.toplevel(target)
        except repo.GitError:
            warn(f"{target} is not a git repository.")
            if not ask_confirm("Run 'git init' there?", default=True):
                return
            root = repo.init(target)
            success(f"Initialised an empty repository at {root}")

        self.config.repo_path = str(root)
        self.config.save()
        self._refresh()
        self._report_project()

    def _report_project(self) -> None:
        state = self.state
        if state is None:
            return
        success(f"Project: {state.root}")
        if state.branch is None:
            error("HEAD is detached — check out a branch before generating anything.")
        else:
            console.print(
                f"  [dim]branch {state.branch} · "
                f"{state.total_commits} commit(s) · "
                f"{'empty repository' if state.empty else 'last commit ' + (repo.recent(state.root, 1) or ['—'])[0]}[/dim]"
            )
        if not state.has_identity:
            warn(
                "This repository has no user.name / user.email configured — git will "
                "refuse to commit. Set them, or fill in the author override under Settings."
            )
        else:
            console.print(f"  [dim]author {state.author_name} <{state.author_email}>[/dim]")
        if state.dirty:
            warn(
                f"{len(state.dirty)} uncommitted change(s) already in the working tree. "
                "Generated commits only ever touch their own files, but undo needs a clean tree."
            )

    # ------------------------------------------------------------------ mode

    def _choose_mode_of_fill(self) -> None:
        self._screen("Fill mode")
        console.print(
            "  [dim]Both modes write the same files and make the same kind of commits.\n"
            "  They differ only in which days get how many.[/dim]"
        )
        self.config.fill_mode = ask_select(
            "How should the commits be laid out?",
            [Choice(label, value=key) for key, label in FILL_MODES.items()],
        )
        self.config.save()

        if self.config.banner_mode and self.config.banner_year is None:
            # A banner with no year is unusable, and last year is the only
            # sensible guess — this year is still being written.
            self.config.banner_year = date.today().year - 1
            self.config.save()
            self._note(f"Year defaulted to {self.config.banner_year}.")

    # ------------------------------------------------------------------ banner

    def banner_entries(self) -> list[tuple[str, Callable[[], None]]]:
        year = self.config.banner_year
        weeks = art.year_span(year)[1] if year else 0
        return [
            (f"Text: {art.normalise(self.config.banner_text) or '(none)'}",
             self._choose_banner_text),
            (f"Year: {year or '(none)'}" + (f" — {weeks} full weeks wide" if year else ""),
             self._choose_banner_year),
            (f"Font: {art.FONTS[self.config.banner_font]}", self._choose_banner_font),
        ]

    def _choose_banner(self) -> None:
        while self._submenu("Banner text & year", self.banner_entries()):
            self._warn_if_unfittable()

    def _choose_banner_year(self) -> None:
        self.config.banner_year = ask_int(
            "Which year?", self.config.banner_year or date.today().year - 1, 1970, 2100
        )
        self._describe_year()

    def _choose_banner_font(self) -> None:
        self.config.banner_font = ask_select(
            "Font", [Choice(label, value=key) for key, label in art.FONTS.items()]
        )

    def _choose_banner_text(self) -> None:
        width = art.year_span(self.config.banner_year)[1] if self.config.banner_year else art.MIN_WEEKS
        console.print(
            f"  [dim]Drawn in capitals across {width} columns. Latin, Cyrillic, digits and "
            "a few punctuation marks.\n"
            f"  Roughly {art.capacity(width, 'big')} characters in the big font, "
            f"{art.capacity(width, 'small')} in the small one.[/dim]"
        )
        self.config.banner_text = ask_text("Banner text:", default=self.config.banner_text)

    def _describe_year(self) -> None:
        year = self.config.banner_year
        if year is None:
            return
        start, weeks = art.year_span(year)
        end = art.cell_date(start, weeks - 1, art.HEIGHT - 1)
        self._note(f"{year} has {weeks} complete weeks: {start} (Sunday) → {end} (Saturday).")
        self._notices.append(
            "  [dim]The part-weeks at either end are left blank — they are the cells "
            "GitHub draws ragged, and painting them would show.[/dim]"
        )

    def _warn_if_unfittable(self) -> None:
        """Say so the moment the text stops fitting, not at generate time."""
        if not (self.config.banner_text.strip() and self.config.banner_year):
            return
        try:
            art.build(self.config)
        except BannerError as exc:
            self._note_warning(f"This will not draw: {exc}")

    def look_entries(self) -> list[tuple[str, Callable[[], None]]]:
        gaps = round(self.config.banner_gaps * 100)
        return [
            (f"Shading: {art.SHADINGS[self.config.banner_shading]}", self._choose_shading),
            (f"Empty days in the background: {gaps}%"
             + ("  (whole field painted)" if not gaps else ""), self._choose_gaps),
            (f"Hours commits fall between: "
             f"{self.config.hour_from:02d}:00 – {self.config.hour_to:02d}:00", self._edit_hours),
        ]

    def _choose_gaps(self) -> None:
        console.print(
            "  [dim]The background has two tones and no more, so an even scatter of them\n"
            "  reads as a texture rather than as randomness. Letting some background days\n"
            "  fall empty adds the one tone the greens cannot: a blank cell.\n"
            "  Letters are never emptied. 0% paints every cell; 15–30% looks lived-in.[/dim]"
        )
        self.config.banner_gaps = ask_percent(
            "Percent of background days to leave empty:", self.config.banner_gaps
        )
        if self.config.banner_shading != "noise" and self.config.banner_gaps:
            self._note_warning("Empty days only apply to noise shading.")

    def _choose_look(self) -> None:
        while self._submenu("Look", self.look_entries()):
            pass

    def _choose_shading(self) -> None:
        console.print(f"  [dim]Only the background varies — the letters are always "
                      f"{art.LETTER} commits.[/dim]")
        self.config.banner_shading = ask_select(
            "Shading", [Choice(label, value=key) for key, label in art.SHADINGS.items()]
        )

    # ------------------------------------------------------------------ dates

    def _choose_dates(self) -> None:
        self._screen("Date range")
        today = date.today()
        presets: list[tuple[str, int]] = [
            ("Last 30 days", 30),
            ("Last 90 days", 90),
            ("Last 6 months", 182),
            ("Last year", 365),
        ]

        choices = [
            Choice(f"{label:<16}{today - timedelta(days=days - 1)} → {today}", value=days)
            for label, days in presets
        ]
        choices.append(Choice("Pick exact dates", value="custom"))
        choices.append(Choice("Back", value=_BACK))

        picked = ask_select("Which range?", choices)
        if picked is _BACK:
            return

        if picked == "custom":
            start = _ask_date("From (YYYY-MM-DD):", self.config.date_from or str(today - timedelta(days=90)))
            end = _ask_date("To (YYYY-MM-DD):", self.config.date_to or str(today))
            if end < start:
                error("The end date is before the start date.")
                return
        else:
            end, start = today, today - timedelta(days=picked - 1)

        if end > today:
            warn("That range runs into the future — those commits will be dated ahead of now.")

        self.config.date_from, self.config.date_to = str(start), str(end)
        self.config.save()
        success(f"Range: {start} → {end} ({(end - start).days + 1} days)")

    # ------------------------------------------------------------------ rate

    def _choose_rate(self) -> None:
        self._screen("Commits per day")
        console.print(
            "  [dim]Each active day gets a random count in this range. "
            "A minimum of 0 lets some days come out empty on their own.[/dim]"
        )
        low = ask_int("Minimum commits per day:", self.config.commits_min, 0, 50)
        high = ask_int("Maximum commits per day:", max(self.config.commits_max, low), low, 50)

        self.config.commits_min, self.config.commits_max = low, high
        self.config.save()
        success(f"{low}–{high} commits on an active day." if low != high
                else f"Exactly {low} commit(s) on an active day.")

    # ------------------------------------------------------------------ rhythm

    def schedule_entries(self) -> list[tuple[str, Callable[[], None]]]:
        return [
            (f"Chance a day is skipped entirely: {round(self.config.rest_day_chance * 100)}%",
             self._choose_rest_days),
            ("Weekends and existing commits", self._choose_schedule_flags),
            (f"Hours commits fall between: "
             f"{self.config.hour_from:02d}:00 – {self.config.hour_to:02d}:00", self._edit_hours),
        ]

    def _choose_schedule(self) -> None:
        while self._submenu("Rhythm & hours", self.schedule_entries()):
            pass

    def _choose_rest_days(self) -> None:
        console.print(
            "  [dim]Every day of the range is rolled against this before anything "
            "else. A steady wall of activity is what looks artificial.[/dim]"
        )
        self.config.rest_day_chance = ask_percent(
            "Percent of days to skip at random:", self.config.rest_day_chance
        )

    def _choose_schedule_flags(self) -> None:
        picked = ask_checkbox(
            "Space toggles · Enter confirms",
            [
                Choice(
                    f"{'Skip weekends':<38}no Saturday or Sunday commits",
                    value="weekends",
                    checked=self.config.skip_weekends,
                ),
                Choice(
                    f"{'Leave days that already have commits':<38}"
                    "rerunning tops up gaps instead of doubling up",
                    value="existing",
                    checked=self.config.skip_days_with_commits,
                ),
            ],
        )
        self.config.skip_weekends = "weekends" in picked
        self.config.skip_days_with_commits = "existing" in picked

    def _edit_hours(self) -> None:
        low = ask_int("Earliest hour (0–23):", self.config.hour_from, 0, 23)
        high = ask_int("Latest hour (1–24):", max(self.config.hour_to, low + 1), low + 1, 24)
        self.config.hour_from, self.config.hour_to = low, high

    # ------------------------------------------------------------------ content

    def content_entries(self) -> list[tuple[str, Callable[[], None]]]:
        return [
            (f"Content: {MODES[self.config.content_mode]}", self._choose_mode),
            (f"Target {PATH_KIND[self.config.content_mode]}: {self.config.content_path}",
             self._choose_path),
            (f"Commit messages: {MESSAGE_STYLES[self.config.message_style]}",
             self._choose_message_style),
        ]

    def _choose_content(self) -> None:
        while self._submenu("What gets written", self.content_entries()):
            pass

    def _choose_message_style(self) -> None:
        self.config.message_style = ask_select(
            "Message style",
            [Choice(label, value=key) for key, label in MESSAGE_STYLES.items()],
        )

    def _choose_mode(self) -> None:
        previous = self.config.content_mode
        picked = ask_select(
            "Content mode",
            [Choice(label, value=key) for key, label in MODES.items()],
        )
        self.config.content_mode = picked
        if picked == previous:
            return

        # A path left at the old mode's default is not a deliberate choice, so
        # move it along quietly. Anything else the user typed is theirs to keep.
        if self.config.content_path == DEFAULT_PATHS[previous]:
            self.config.content_path = DEFAULT_PATHS[picked]
            self._note(f"Target {PATH_KIND[picked]} switched to {self.config.content_path}")
        elif path_problem(picked, self.config.content_path) is not None:
            self.config.content_path = DEFAULT_PATHS[picked]
            self._note_warning(
                f"Old target does not fit this mode — using {self.config.content_path}"
            )

    def _choose_path(self) -> None:
        mode = self.config.content_mode
        kind = PATH_KIND[mode]
        console.print(
            f"  [dim]Relative to the project folder. This is the only {kind} "
            "the tool ever writes to.[/dim]"
        )
        value = ask_text(
            f"Target {kind}:",
            default=self.config.content_path,
            validate=lambda text: path_problem(mode, text) or True,
        )
        self.config.content_path = value.strip("/")

    # ------------------------------------------------------------------ preview

    def _build_plan(self) -> tuple[Plan, Banner | None]:
        """The plan, plus the banner it came from when there is one."""
        assert self.state is not None

        if self.config.banner_mode:
            banner = art.build(self.config)
            counts = repo.commit_counts(self.state.root)
            plan = planning.build_banner(
                self.config, banner, existing=counts, rng=Random(self.config.seed)
            )
            return plan, banner

        existing = repo.commit_days(self.state.root) if self.config.skip_days_with_commits else set()
        return planning.build(
            self.config, existing_days=existing, rng=Random(self.config.seed)
        ), None

    def _preview(self) -> None:
        self._refresh()
        if self.state is None:
            error("The project folder is not usable — set it again.")
            return

        self._screen("Plan preview")
        with console.status("[yellow]Reading history…", spinner="dots"):
            plan, banner = self._build_plan()

        if banner is not None:
            self._render_banner(banner)
        self._render_plan(plan, banner)
        console.print()
        if self.config.seed is None:
            info(
                "This layout is not seeded — Generate will roll a different (equally "
                "valid) one. Set a seed under Settings to pin it down."
            )
        else:
            info("Seeded — Generate will reproduce exactly this layout.")

    def _render_banner(self, banner: Banner) -> None:
        """The picture itself, in GitHub's own shades.

        Two characters per cell keeps the squares square; on a narrow terminal
        that will not fit, so it falls back to one and a slightly squashed
        picture rather than wrapping into nonsense.
        """
        peak = banner.peak
        wide = console.width >= banner.weeks * 2 + 6
        block = "██" if wide else "█"

        console.print()
        for row in range(art.HEIGHT):
            line = "".join(
                f"[{_SHADES[art.shade(count, peak)]}]{block}[/]"
                for count in banner.counts[row]
            )
            console.print(f"  {line}")
        console.print(
            f"  [dim]{banner.text}  ·  {banner.font} font  ·  "
            f"{banner.weeks}×{art.HEIGHT} cells  ·  {banner.start} → {banner.end}[/dim]"
        )
        if not wide:
            console.print(
                "  [dim]Terminal is too narrow for square cells — widen it for a truer look.[/dim]"
            )

    def _render_plan(self, plan: Plan, banner: Banner | None = None) -> None:
        summary = Table.grid(padding=(0, 2))
        summary.add_column(style="yellow", no_wrap=True)
        summary.add_column()

        if banner is not None:
            total_days = banner.weeks * art.HEIGHT
            summary.add_row("Commits", f"[bold]{plan.commits}[/bold]")
            if plan.commits != banner.total:
                summary.add_row(
                    "Already there",
                    f"{banner.total - plan.commits} of the {banner.total} the picture needs",
                )
            summary.add_row("Cells", f"{plan.active_days} of {total_days} still to fill")
            summary.add_row("Shading", art.palette())
        else:
            span = self.config.span()
            assert span is not None
            start, end = span
            total_days = (end - start).days + 1
            summary.add_row("Commits", f"[bold]{plan.commits}[/bold]")
            summary.add_row("Active days", f"{plan.active_days} of {total_days}")
            if plan.commits:
                summary.add_row(
                    "Average", f"{plan.commits / max(plan.active_days, 1):.1f} per active day"
                )
            skipped: list[str] = []
            if plan.already_committed:
                skipped.append(f"{plan.already_committed} already had commits")
            if plan.weekends:
                skipped.append(f"{plan.weekends} weekend days")
            if plan.rest_days:
                skipped.append(f"{plan.rest_days} days off")
            if skipped:
                summary.add_row("Skipped", "[dim] · [/dim]".join(skipped))

        summary.add_row("Target", f"{self.config.content_path} [dim]in {self.config.repo_path}[/dim]")

        console.print()
        console.print(Panel(summary, title="Plan", title_align="left",
                            border_style="yellow", padding=(0, 1), expand=False))

        if not plan.commits:
            if banner is not None:
                success("The picture is already there — nothing left to commit.")
            else:
                warn("Nothing to do — every day in the range was skipped.")
            return

        months = plan.by_month()
        peak = max(count for _, count in months)
        table = Table(box=None, pad_edge=False, show_edge=False)
        table.add_column("Month", style="cyan", no_wrap=True)
        table.add_column("Commits", justify="right", no_wrap=True)
        table.add_column("", no_wrap=True)
        for month, count in months:
            width = max(1, round(count / peak * _MONTH_BAR_WIDTH))
            table.add_row(month, str(count), f"[green]{'█' * width}[/green]")
        console.print()
        console.print(table)

        if banner is not None:
            # The picture above already says which days get what; a table of
            # 350-odd rows would say it again, worse.
            return

        sample = Table(box=None, pad_edge=False, show_edge=False)
        sample.add_column("Day", style="cyan", no_wrap=True)
        sample.add_column("Commits", justify="right", no_wrap=True)
        sample.add_column("Times", style="dim")
        for day in plan.days[:8]:
            sample.add_row(
                f"{day.day}", str(len(day.times)),
                ", ".join(f"{moment:%H:%M}" for moment in day.times[:8])
                + (" …" if len(day.times) > 8 else ""),
            )
        console.print()
        console.print(sample)
        if len(plan.days) > 8:
            console.print(f"  [dim]… and {len(plan.days) - 8} more day(s)[/dim]")

    # ------------------------------------------------------------------ generate

    def _generate(self) -> None:
        self._refresh()
        state = self.state
        if state is None:
            error("The project folder is not usable — set it again.")
            return

        self._screen("Generate")

        if state.branch is None:
            error("HEAD is detached. Check out a branch first, or the commits will be orphaned.")
            return
        if not (state.has_identity or (self.config.author_name and self.config.author_email)):
            error(
                "No commit identity. Set user.name / user.email in that repository, "
                "or fill in the author override under Settings."
            )
            return
        if repo.index_dirty(state.root):
            error(
                "Something is already staged in that repository. Commit or unstage it first — "
                "generated commits must not be mixed with your own work."
            )
            return

        with console.status("[yellow]Reading history…", spinner="dots"):
            plan, banner = self._build_plan()

        if banner is not None:
            self._render_banner(banner)
        self._render_plan(plan, banner)
        if not plan.commits:
            return

        if banner is not None:
            self._warn_about_the_year(banner)

        dates = (
            f"across {banner.year}" if banner is not None
            else f"dated {self.config.date_from} to {self.config.date_to}"
        )
        # Every commit is its own git invocation, so a full-year banner is
        # minutes of work. Better said before the confirmation than discovered
        # halfway through it.
        slow = (
            "\n\nThat is a lot of commits — expect it to take a few minutes. "
            "Ctrl-C is safe: whatever has landed stays undoable."
            if plan.commits > 300
            else ""
        )
        console.print()
        console.print(
            Panel(
                f"Writes to [bold]{self.config.content_path}[/bold] and makes "
                f"[bold]{plan.commits}[/bold] commit(s) on branch "
                f"[bold]{state.branch}[/bold], {dates}.{slow}\n\n"
                "[yellow]Nothing is pushed.[/yellow] The commits stay local until you "
                "push them yourself, and 'Remove generated commits' can take them back "
                "for as long as HEAD has not moved on.",
                title="About to run",
                border_style="yellow",
                padding=(0, 2),
            )
        )
        if state.dirty:
            warn(
                f"{len(state.dirty)} uncommitted change(s) in the working tree. They will not "
                "be committed, but undo will refuse to run until the tree is clean."
            )

        typed = ask_text(
            f"Type {plan.commits} to make these {plan.commits} commit(s), or anything else to cancel:"
        )
        if typed.strip() != str(plan.commits):
            info("Cancelled — nothing was written.")
            return

        outcome = self._run_plan(plan)
        self._report_outcome(outcome, state.branch)
        self._refresh()

    def _warn_about_the_year(self, banner: Banner) -> None:
        """Commits already in that year decide the shading as much as ours do.

        GitHub scales the whole year against its busiest day, so one pre-existing
        day with more commits than the brightest cell pushes the entire picture
        down a shade or two — the lettering can vanish into the background.
        """
        assert self.state is not None
        counts = repo.commit_counts(self.state.root)
        inside = {
            day: count for day, count in counts.items()
            if banner.start <= day <= banner.end
        }
        outside = {
            day: count for day, count in counts.items()
            if day.year == banner.year and not (banner.start <= day <= banner.end)
        }

        # Commits can be added to a day but never taken off it, so a cell that
        # is already busier than the new picture wants stays wrong. That is the
        # case a wipe exists for, and it is worth naming rather than leaving the
        # user to wonder why the redraw came out looking like the old one.
        overshot = sum(1 for day, want in banner.cells() if inside.get(day, 0) > want)
        if overshot:
            warn(
                f"{overshot} cell(s) already carry more commits than this picture wants. "
                "Commits can only be added, so those stay as they are and the result will "
                "be a blend of the old picture and the new one. Use 'Remove generated "
                "commits' first to start clean."
            )

        loudest = max(inside.values(), default=0)
        if loudest > banner.peak:
            warn(
                f"A day inside the canvas already has {loudest} commits, more than the "
                f"{banner.peak} a letter cell uses — GitHub scales the year against its "
                "busiest day, so the picture will come out dim. Use a repository without "
                f"commits in {banner.year}."
            )
        if outside:
            warn(
                f"{sum(outside.values())} commit(s) sit in {banner.year} but outside the "
                "canvas, in the part-weeks at either end. They will show up as stray "
                "squares beside the picture."
            )

    def _run_plan(self, plan: Plan) -> runner.Outcome:
        progress = Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(complete_style="green"),
            MofNCompleteColumn(),
            TimeRemainingColumn(),
            console=console,
        )
        with progress:
            task = progress.add_task("Committing", total=plan.commits)

            def on_commit(index: int, total: int, when: datetime) -> None:
                progress.update(task, completed=index, description=f"Committing — {when:%Y-%m-%d}")

            return runner.execute(self.config, plan, rng=Random(self.config.seed),
                                  on_commit=on_commit)

    def _report_outcome(self, outcome: runner.Outcome, branch: str) -> None:
        console.print()
        if outcome.interrupted:
            warn("Stopped early — the commits made so far are already recorded and undoable.")
        if outcome.empty:
            warn(f"{outcome.empty} slot(s) produced no change and were skipped.")
        if outcome.failures:
            warn(f"{len(outcome.failures)} commit(s) failed:")
            for when, reason in outcome.failures[:5]:
                console.print(f"    [dim]{when:%Y-%m-%d %H:%M}: {reason}[/dim]")
            if len(outcome.failures) > 5:
                console.print(f"    [dim]… and {len(outcome.failures) - 5} more[/dim]")

        if not outcome.made:
            error("No commits were made.")
            return

        span = outcome.run.span
        success(
            f"Made {outcome.made} commit(s)"
            + (f" dated {span[0]} → {span[1]}" if span else "")
            + f" on {branch}."
        )

        assert self.state is not None
        recent = repo.recent(self.state.root, 5)
        if recent:
            console.print()
            for line in recent:
                console.print(f"    [dim]{line}[/dim]")

        console.print()
        info(f"Nothing was pushed. When you are ready: [bold]git push origin {branch}[/bold]")

    # ------------------------------------------------------------------ undo

    def _undo(self) -> None:
        self._refresh()
        if self.state is None:
            error("The project folder is not usable — set it again.")
            return

        self._screen("Remove generated commits")
        recorded = [run for run in journal.load(self.state.root) if run.entries]
        if not recorded:
            info("No generated run recorded for this repository.")
            return

        chain = runner.removable(self.state.root, recorded)
        if not chain:
            error(
                "HEAD has moved since the last run, so a reset would take your own "
                "commits with it. Nothing was changed."
            )
            return

        self._render_runs(chain, len(recorded))
        picked = self._pick_rewind(chain)
        if picked is None:
            return

        console.print()
        warn("This runs 'git reset --hard'. Anything committed after these would go too.")
        console.print(
            "  [dim]If you already pushed these commits, this only changes your local "
            "branch — the remote keeps them until you force-push.[/dim]"
        )
        total = sum(run.commits for run in picked)
        if not ask_confirm(f"Remove {total} commit(s)?", default=False):
            info("Cancelled — nothing was changed.")
            return

        rewind = runner.undo(self.state.root, picked)
        success(
            f"Removed {rewind.commits} commit(s)"
            + (f" from {rewind.runs} runs" if rewind.runs > 1 else "")
            + "."
        )
        if rewind.files_left:
            info(f"The generated files are still on disk under {self.config.content_path} — "
                 "delete them yourself if you want them gone.")
        self._refresh()

    def _render_runs(self, chain: list[runner.Run], recorded: int) -> None:
        table = Table(box=None, pad_edge=False, show_edge=False)
        table.add_column("Run", style="cyan", no_wrap=True)
        table.add_column("Commits", justify="right", no_wrap=True)
        table.add_column("Dated", style="dim")
        for run in chain:
            span = run.span
            table.add_row(
                run.started_at[:16].replace("T", " "),
                str(run.commits),
                f"{span[0]} → {span[1]}" if span else "—",
            )
        console.print()
        console.print(table)

        stranded = recorded - len(chain)
        if stranded:
            console.print()
            warn(
                f"{stranded} older run(s) cannot be reached: commits that are not mine sit "
                "between them and here, and a reset that far back would take those too."
            )

    def _pick_rewind(self, chain: list[runner.Run]) -> list[runner.Run] | None:
        """One run or the lot. Returns None when the user backs out."""
        newest, total = chain[0], sum(run.commits for run in chain)
        choices = [
            Choice(f"The last run   ({newest.commits} commits)", value=[newest])
        ]
        if len(chain) > 1:
            choices.append(
                Choice(
                    f"Everything generated here   ({len(chain)} runs, {total} commits)",
                    value=chain,
                )
            )
        choices.append(Choice("Back", value=_BACK))

        console.print()
        picked = ask_select("Remove what?", choices)
        return None if picked is _BACK else picked

    # ------------------------------------------------------------------ settings

    def _settings(self) -> None:
        while self._submenu("Settings", self.settings_entries()):
            pass

    def settings_entries(self) -> list[tuple[str, Callable[[], None]]]:
        seed = self.config.seed if self.config.seed is not None else "none (rolled from the settings)"
        author = (
            f"{self.config.author_name} <{self.config.author_email}>"
            if self.config.author_name and self.config.author_email
            else "whatever the repository is configured with"
        )
        return [
            (f"Plan seed: {seed}", self._choose_seed),
            (f"Skip repository hooks on commit: {'yes' if self.config.skip_hooks else 'no'}",
             self._choose_hooks),
            (f"Commit author: {author}", self._choose_author),
            ("Where state is stored", self._show_storage),
        ]

    def _choose_seed(self) -> None:
        console.print(
            "  [dim]A seed pins the layout, so two different texts can be given the same "
            "one deliberately. Blank is not random — a banner is rolled from its own "
            "settings, and a date range from a fresh roll each run.[/dim]"
        )
        raw = ask_text(
            "Seed (blank for none):",
            default="" if self.config.seed is None else str(self.config.seed),
            validate=lambda text: not text.strip() or text.strip().isdigit()
            or "Enter a whole number, or leave blank",
        )
        self.config.seed = int(raw) if raw.strip() else None

    def _choose_hooks(self) -> None:
        console.print(
            "  [dim]pre-commit hooks in the target repository will run linters over "
            "generated files and fail the run. Skipping them is usually what you want.[/dim]"
        )
        self.config.skip_hooks = ask_confirm(
            "Skip hooks (git commit --no-verify)?", default=self.config.skip_hooks
        )

    def _show_storage(self) -> None:
        self._note(f"Config and run journal: [bold]{app_dir()}[/bold]")
        self._notices.append("  [dim]Set YAPGIT_HOME to move it elsewhere.[/dim]")

    def _choose_author(self) -> None:
        console.print(
            "  [dim]Commits count towards a contribution graph only if the author email "
            "matches one on the hosting account. Blank means git's own settings.[/dim]"
        )
        name = ask_text("Author name (blank to unset):", default=self.config.author_name or "")
        email = ask_text("Author email (blank to unset):", default=self.config.author_email or "")
        self.config.author_name = name or None
        self.config.author_email = email or None
        if bool(self.config.author_name) != bool(self.config.author_email):
            warn("Set both or neither — a half-filled override is ignored by git.")


def _ask_date(message: str, default: str) -> date:
    def validate(value: str) -> bool | str:
        try:
            date.fromisoformat(value.strip())
        except ValueError:
            return "Use YYYY-MM-DD"
        return True

    return date.fromisoformat(ask_text(message, default=default, validate=validate))


def main() -> int:
    """Console-script entry point."""
    if not terminal_available():
        console.print(
            "[red]✗[/red] Yapgit is interactive and needs a real terminal — "
            "stdin or stdout is redirected.\n"
            "  [dim]Run it directly in a console rather than through a pipe.[/dim]"
        )
        return 2

    app = App()
    try:
        app.start()
        app.loop()
    except UserQuit:
        pass
    except NoTerminal:
        console.print("[red]✗[/red] No usable console for interactive prompts.")
        return 2
    except KeyboardInterrupt:
        console.print("\n[dim]Interrupted.[/dim]")
        return 130

    console.print("\n[dim]Bye.[/dim]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
