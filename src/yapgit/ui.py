"""Console plumbing: one Rich console, one questionary style, prompt helpers.

Every prompt returns `None` when the user hits Ctrl-C or Esc; the helpers here
turn that into `UserQuit` so callers never have to special-case it.
"""

from __future__ import annotations

import sys
from typing import Any, Iterable, Sequence

import questionary
from questionary import Choice, Style
from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from . import logo

try:  # Windows-only; the module exists elsewhere but asserts on import.
    if sys.platform != "win32":
        raise ImportError
    from prompt_toolkit.output.win32 import NoConsoleScreenBufferError
except ImportError:  # pragma: no cover - platform dependent

    class NoConsoleScreenBufferError(Exception):
        pass


console = Console(highlight=False)

STYLE = Style(
    [
        ("qmark", "fg:#d78700 bold"),
        ("question", "bold"),
        ("answer", "fg:#d78700 bold"),
        ("pointer", "fg:#d78700 bold"),
        ("highlighted", "fg:#d78700 bold"),
        ("selected", "fg:#d78700"),
        ("separator", "fg:#6c6c6c"),
        ("instruction", "fg:#6c6c6c italic"),
        ("disabled", "fg:#6c6c6c italic"),
    ]
)


class UserQuit(Exception):
    """The user cancelled a prompt."""


class NoTerminal(Exception):
    """Prompts need a real console; stdin or stdout is not one."""


def terminal_available() -> bool:
    """Interactive prompts need a real console on both ends."""
    try:
        return sys.stdin.isatty() and sys.stdout.isatty()
    except (AttributeError, ValueError):
        return False


def _ask(question: Any) -> Any:
    try:
        answer = question.unsafe_ask()
    except (KeyboardInterrupt, EOFError) as exc:
        raise UserQuit from exc
    except NoConsoleScreenBufferError as exc:
        raise NoTerminal from exc
    if answer is None:
        raise UserQuit
    return answer


def ask_text(message: str, *, default: str = "", validate=None) -> str:
    return _ask(
        questionary.text(message, default=default, validate=validate, style=STYLE)
    ).strip()


def ask_path(message: str, *, default: str = "", validate=None) -> str:
    """Like `ask_text`, but with tab completion over the filesystem."""
    return _ask(
        questionary.path(message, default=default, validate=validate, style=STYLE)
    ).strip()


def ask_select(message: str, choices: Sequence[Choice | str], *, default=None) -> Any:
    return _ask(questionary.select(message, choices=list(choices), default=default, style=STYLE))


def ask_confirm(message: str, *, default: bool = False) -> bool:
    return _ask(questionary.confirm(message, default=default, style=STYLE, auto_enter=False))


def ask_checkbox(message: str, choices: Iterable[Choice], *, validate=None) -> list[Any]:
    """Space toggles, Enter confirms.

    Unlike a select, an empty answer is meaningful here ("none of these"), so
    there is no default validator — pass one only where empty makes no sense.
    questionary rejects an explicit `validate=None`, hence the conditional.
    """
    extra = {} if validate is None else {"validate": validate}
    return _ask(questionary.checkbox(message, choices=list(choices), style=STYLE, **extra))


def ask_int(message: str, current: int, low: int, high: int) -> int:
    def validate(value: str) -> bool | str:
        text = value.strip()
        if not text.lstrip("-").isdigit():
            return "Enter a whole number"
        return low <= int(text) <= high or f"Must be between {low} and {high}"

    return int(ask_text(message, default=str(current), validate=validate))


def ask_float(message: str, current: float, low: float, high: float) -> float:
    def validate(value: str) -> bool | str:
        try:
            number = float(value.strip().replace(",", "."))
        except ValueError:
            return "Enter a number"
        return low <= number <= high or f"Must be between {low} and {high}"

    return float(ask_text(message, default=f"{current:g}", validate=validate).replace(",", "."))


def ask_percent(message: str, current: float) -> float:
    """Asked as a whole percentage, stored as a 0.0-1.0 fraction."""
    return ask_int(message, round(current * 100), 0, 100) / 100


# --------------------------------------------------------------------------
# Choice titles are plain strings, and have to stay that way.
#
# questionary also accepts a list of (style, text) fragments, which is the only
# way to colour part of a row — but it renders those with `tokens.extend(title)`
# and never adds the `highlighted` class, so a row built that way is the one row
# in the menu that does not light up under the cursor. Dimming half a label is
# not worth a menu that looks broken, so the helpers that made fragments are
# gone: anything extra belongs in the string.
#
# Rich markup ("[dim]…") is no good either — prompt_toolkit draws these, not
# Rich, so it would print literally. Rich markup is only valid in console.print.


def clear() -> None:
    """Wipe the screen so a menu redraws in place instead of scrolling away."""
    console.clear()


def pause(message: str = "Press any key to go back…") -> None:
    """Hold a screen the user needs to read before it is cleared away.

    Never raises: a Ctrl-C here means "I have read it", not "abandon the app".
    """
    try:
        questionary.press_any_key_to_continue(message, style=STYLE).unsafe_ask()
    except (KeyboardInterrupt, EOFError, NoConsoleScreenBufferError):
        pass


def logo_fits(*, rows_to_spare: int = 0) -> bool:
    """Whether the artwork can be drawn without wrapping or crowding the screen."""
    size = console.size
    return size.width >= logo.WIDTH and size.height >= logo.HEIGHT + rows_to_spare


def banner(*, art: bool = False, rows_to_spare: int = 1) -> None:
    """The header. `art` asks for the logo, and gets it only where it fits.

    Rich parses the raw escapes back into its own styles, so the artwork goes
    through the same renderer as everything else rather than being written
    around it. `rows_to_spare` is what the caller still needs below.
    """
    console.print()
    if art and logo_fits(rows_to_spare=rows_to_spare):
        for line in logo.LINES:
            console.print(Text.from_ansi(line), no_wrap=True, crop=True)
        return
    console.print(
        Panel(
            Text.from_markup(
                "[bold]Yapgit[/bold]  ·  fills a repository with back-dated commits\n"
                "[dim]Writes files, commits them at past timestamps, and never pushes.[/dim]"
            ),
            border_style="yellow",
            padding=(0, 2),
        )
    )


def rule(title: str) -> None:
    console.rule(f"[bold yellow]{title}", style="yellow")


def info(message: str) -> None:
    console.print(f"[cyan]›[/cyan] {message}")


def warn(message: str) -> None:
    console.print(f"[yellow]![/yellow] {message}")


def error(message: str) -> None:
    console.print(f"[red]✗[/red] {message}")


def success(message: str) -> None:
    console.print(f"[green]✓[/green] {message}")
