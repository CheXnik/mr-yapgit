"""The banner artwork, as raw ANSI.

Kept as data rather than drawn with Rich styles: it arrived as a finished piece
of terminal art and the escape sequences are the piece. Rich parses them back
into its own styles at print time, so the console still handles the layout.

114 columns is wider than a default terminal, so callers check `fits` first and
fall back to the plain header when it would wrap into confetti.

The red fill inside the letters is repainted orange here rather than by hand, so
the original stays readable next to the mapping that changed it. The outline is
not touched.
"""

from __future__ import annotations

import re

WIDTH = 114
HEIGHT = 11

# Only the fill is repainted. The white and grey outline is what gives the piece
# its shape, and the black field is what it sits on — both are left exactly as
# drawn, as are the handful of cyan sparks, which read as a deliberate cool
# accent against the fill rather than as part of it.
#
# That leaves the red interior, which keeps its own gradient: bright red and dark
# red become a bright and a dark orange, in that order. Orange has no slot in the
# sixteen colours the piece was drawn in, hence the move to 256-colour.
#
# Red-on-red is a solid block in the original, so both ends of that pair map to
# the same tone and it stays solid.
_ORANGE: dict[str, str] = {
    "91": "38;5;202",  # bright red #ff5f00
    "31": "38;5;130",  # red        #af5f00
    "41": "48;5;130",  # red background, matching fg 31
}

_SGR = re.compile(r"\x1b\[([0-9;]*)m")


def repaint(line: str) -> str:
    """Swap every colour for its orange counterpart, leaving the glyphs alone."""
    return _SGR.sub(
        lambda match: "\x1b["
        + ";".join(_ORANGE.get(part, part) for part in match.group(1).split(";"))
        + "m",
        line,
    )


_ORIGINAL: tuple[str, ...] = (
    '\x1b[0;97;40m▄▄▄▄▄▄▄▄\x1b[0;37;40m▄\x1b[0;90;40m▄\x1b[0;97;40m▄▄▄▄▄▄▄▄\x1b[0;37;40m▄▄\x1b[0;90;40m▄\x1b[0;37;40m    \x1b[0;97;40m▄\x1b[0;97;47m▀▀▀▀▀▀▀\x1b[0;97;40m▄\x1b[0;37;40m              \x1b[0;97;40m▄▄\x1b[0;97;47m▀▀▀▀▀▄▄\x1b[0;90;47m▀\x1b[0;37;40m▄\x1b[0;90;40m▄\x1b[0;37;40m        \x1b[0;97;40m▄\x1b[0;97;47m▀\x1b[0;97;40m▀▀▀▀▀\x1b[0;97;47m▄▄\x1b[0;90;47m▀\x1b[0;37;40m▄\x1b[0;90;40m▄\x1b[0;37;40m \x1b[0;97;40m▄▄▄▄▄▄▄▄\x1b[0;37;40m▄▄\x1b[0;90;40m▄\x1b[0;37;40m \x1b[0;97;40m▄\x1b[0;97;47m▀\x1b[0;97;40m▀▀▀▀▀▀▀▀▀▀▀▀▀\x1b[0;97;47m▄▄\x1b[0;90;47m▀\x1b[0;37;40m▄\x1b[0;90;40m▄\x1b[0;37;40m \x1b[0m',
    '\x1b[0;97;40m█\x1b[0;37;40m█▀▀▀▀▀\x1b[0;97;40m█\x1b[0;37;40m█\x1b[0;90;40m█\x1b[0;97;40m█\x1b[0;37;40m█▀▀▀▀▀\x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m   \x1b[0;97;40m█\x1b[0;97;47m \x1b[0;37;40m▀  \x1b[0;91;40m▄▄■\x1b[0;37;40m \x1b[0;97;40m█\x1b[0;97;47m \x1b[0;90;40m▄\x1b[0;37;40m          \x1b[0;97;40m▄\x1b[0;97;47m▀\x1b[0;37;40m▀   \x1b[0;91;40m■\x1b[0;37;40m \x1b[0;91;40m▄▄\x1b[0;37;40m \x1b[0;97;40m▀\x1b[0;97;47m▄\x1b[0;37;40m█\x1b[0;90;47m▀\x1b[0;90;40m▄\x1b[0;37;40m    \x1b[0;97;40m▄\x1b[0;97;47m▀\x1b[0;37;40m▀        \x1b[0;97;40m█\x1b[0;37;40m█\x1b[0;90;47m▀\x1b[0;90;40m▄\x1b[0;97;40m█\x1b[0;37;40m█▀▀▀▀▀\x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;97;40m█\x1b[0;37;40m█ \x1b[0;91;40m▄▀▀■\x1b[0;96;40m·\x1b[0;37;40m  \x1b[0;96;40m·\x1b[0;91;40m■▄\x1b[0;37;40m     \x1b[0;97;40m█\x1b[0;37;40m█\x1b[0;90;47m▀\x1b[0;90;40m▄\x1b[0m',
    '\x1b[0;97;40m█\x1b[0;37;40m█ \x1b[0;91;40m▄■\x1b[0;37;40m  \x1b[0;97;40m█\x1b[0;37;40m█\x1b[0;90;40m█\x1b[0;97;40m█\x1b[0;37;40m█ \x1b[0;91;40m▄■\x1b[0;37;40m  \x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m   \x1b[0;97;40m█\x1b[0;97;47m \x1b[0;37;40m \x1b[0;91;40m▄▀\x1b[0;37;40m     \x1b[0;97;40m█\x1b[0;37;40m█\x1b[0;90;47m█\x1b[0;37;40m        \x1b[0;97;40m█\x1b[0;37;40m█         \x1b[0;91;40m▀▄\x1b[0;37;40m \x1b[0;97;40m█\x1b[0;37;40m█\x1b[0;90;47m▀\x1b[0;90;40m▄\x1b[0;37;40m  \x1b[0;97;40m█\x1b[0;37;40m█  \x1b[0;91;40m▄■\x1b[0;96;40m·\x1b[0;37;40m     \x1b[0;97;40m█\x1b[0;97;47m \x1b[0;37;40m█\x1b[0;90;40m█\x1b[0;97;40m█\x1b[0;37;40m█ \x1b[0;91;40m▄■\x1b[0;37;40m  \x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;97;40m█\x1b[0;37;40m█\x1b[0;96;40m·\x1b[0;37;40m          \x1b[0;91;40m▀■\x1b[0;96;40m·\x1b[0;37;40m  \x1b[0;97;40m█\x1b[0;97;47m \x1b[0;37;40m█\x1b[0;90;40m█\x1b[0m',
    '\x1b[0;97;40m█\x1b[0;97;47m \x1b[0;91;40m▐\x1b[0;37;40m    \x1b[0;97;40m█\x1b[0;37;40m█\x1b[0;90;40m█\x1b[0;97;40m█\x1b[0;97;47m \x1b[0;91;40m▐\x1b[0;37;40m    \x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m  \x1b[0;97;40m▐\x1b[0;97;47m▌\x1b[0;37;40m▌\x1b[0;91;40m▐\x1b[0;37;40m  \x1b[0;97;40m▄\x1b[0;37;40m     \x1b[0;97;40m█\x1b[0;37;40m█\x1b[0;90;47m█\x1b[0;37;40m      \x1b[0;97;40m▐\x1b[0;97;47m▌\x1b[0;37;40m▌    \x1b[0;97;40m▄\x1b[0;97;47m▀\x1b[0;97;40m▄\x1b[0;37;40m▄   \x1b[0;91;40m▌\x1b[0;97;40m▐\x1b[0;97;47m▌\x1b[0;37;40m█\x1b[0;90;47m▐\x1b[0;90;40m▌\x1b[0;97;40m▐\x1b[0;97;47m▌\x1b[0;37;40m▌\x1b[0;91;40m▄▀\x1b[0;37;40m  \x1b[0;97;40m▄\x1b[0;97;47m▀▀\x1b[0;97;40m▄▄\x1b[0;97;47m▀\x1b[0;37;40m█\x1b[0;90;47m▄\x1b[0;90;40m▀\x1b[0;37;40m \x1b[0;97;40m█\x1b[0;97;47m \x1b[0;91;40m▐\x1b[0;37;40m    \x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;97;40m▀\x1b[0;97;47m▄▄\x1b[0;97;40m▀▀█\x1b[0;97;47m▌\x1b[0;37;40m▌ \x1b[0;31;40m░░\x1b[0;37;40m \x1b[0;97;40m▄\x1b[0;97;47m▀▀▄\x1b[0;97;40m▄\x1b[0;97;47m▀\x1b[0;37;40m█\x1b[0;90;47m▄\x1b[0;90;40m▀\x1b[0;37;40m \x1b[0m',
    '\x1b[0;97;40m█\x1b[0;37;40m█ \x1b[0;31;40m░░░░\x1b[0;97;40m█\x1b[0;37;40m█\x1b[0;90;47m▀\x1b[0;97;40m█\x1b[0;37;40m█ \x1b[0;31;40m░░░\x1b[0;37;40m \x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m  \x1b[0;97;40m▐\x1b[0;97;47m▌\x1b[0;37;40m▌\x1b[0;91;40m▐\x1b[0;37;40m \x1b[0;97;40m▐\x1b[0;97;47m▌\x1b[0;97;40m█\x1b[0;37;40m     \x1b[0;97;40m█\x1b[0;37;40m█\x1b[0;90;47m█\x1b[0;37;40m     \x1b[0;97;40m█\x1b[0;37;40m█    \x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;97;40m█\x1b[0;37;40m    \x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m \x1b[0;97;40m█\x1b[0;37;40m█ \x1b[0;91;40m▌\x1b[0;37;40m  \x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;47m▄\x1b[0;90;40m▀▀\x1b[0;37;40m     \x1b[0;97;40m█\x1b[0;37;40m█  \x1b[0;31;40m▄▄\x1b[0;37;40m \x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m     \x1b[0;97;40m█\x1b[0;37;40m█ \x1b[0;31;40m▒▒▒\x1b[0;37;40m \x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m      \x1b[0m',
    '\x1b[0;97;40m█\x1b[0;37;40m█ \x1b[0;31;40m░▒▒░\x1b[0;97;40m▀▀▀▀▀\x1b[0;31;40m▒▒▒▒▌\x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m  \x1b[0;97;40m█\x1b[0;97;47m \x1b[0;37;40m \x1b[0;31;40m▄\x1b[0;37;40m \x1b[0;97;40m█\x1b[0;97;47m \x1b[0;97;40m▐▌\x1b[0;31;40m▄▓▓▄\x1b[0;37;40m \x1b[0;97;40m█\x1b[0;37;40m█\x1b[0;90;47m█\x1b[0;37;40m    \x1b[0;97;40m█\x1b[0;37;40m█    \x1b[0;97;40m▀▀▀▀\x1b[0;37;40m   \x1b[0;97;40m▄\x1b[0;97;47m▀\x1b[0;37;40m█\x1b[0;90;47m▄\x1b[0;90;40m▀\x1b[0;37;40m  \x1b[0;97;40m█\x1b[0;37;40m█    \x1b[0;97;40m█\x1b[0;37;40m█\x1b[0;97;40m█▀▀▀▀█\x1b[0;37;40m▄  \x1b[0;97;40m█\x1b[0;37;40m█ \x1b[0;31;40m▓\x1b[0;31;41m▓▒\x1b[0;37;40m \x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m     \x1b[0;97;40m█\x1b[0;37;40m█\x1b[0;31;40m▐▓▓▓▌\x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m      \x1b[0m',
    '\x1b[0;37;40m \x1b[0;97;40m▀\x1b[0;97;47m▄\x1b[0;97;40m▄\x1b[0;37;40m \x1b[0;31;40m▀▀▀▀▀▀▀▓▓▓▓▌\x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m  \x1b[0;97;40m█\x1b[0;97;47m \x1b[0;31;40m▐\x1b[0;31;41m▒\x1b[0;97;40m▐\x1b[0;97;47m▌▄\x1b[0;97;40m▄\x1b[0;97;47m▀\x1b[0;37;40m▄\x1b[0;31;40m▀█\x1b[0;31;41m▒\x1b[0;31;40m▄\x1b[0;37;40m \x1b[0;97;40m█\x1b[0;37;40m█\x1b[0;90;47m█\x1b[0;37;40m   \x1b[0;97;40m█\x1b[0;37;40m█ \x1b[0;31;40m░░▌\x1b[0;97;40m▄▄▄▄▄\x1b[0;97;47m▀▀\x1b[0;37;40m█\x1b[0;90;47m▄\x1b[0;90;40m▀\x1b[0;37;40m    \x1b[0;97;40m█\x1b[0;37;40m█ \x1b[0;31;40m▄▒░\x1b[0;97;40m▐\x1b[0;97;47m▌\x1b[0;97;40m█▄\x1b[0;37;40m \x1b[0;91;40m■\x1b[0;37;40m \x1b[0;97;40m█\x1b[0;90;47m░▒\x1b[0;90;40m▄\x1b[0;97;40m█\x1b[0;37;40m█ \x1b[0;31;41m▒░\x1b[0;31;40m█\x1b[0;37;40m \x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m     \x1b[0;97;40m█\x1b[0;37;40m█\x1b[0;31;40m▐\x1b[0;31;41m▓\x1b[0;31;40m██▌\x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m      \x1b[0m',
    '\x1b[0;37;40m    \x1b[0;97;40m▀▀▀▀▀▀█\x1b[0;37;40m█\x1b[0;31;40m▐██▒\x1b[0;37;40m \x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m \x1b[0;97;40m▐\x1b[0;97;47m▌\x1b[0;37;40m▌\x1b[0;31;40m▓\x1b[0;31;41m░\x1b[0;31;40m▄\x1b[0;97;40m▀\x1b[0;37;40m█▀▀\x1b[0;31;40m▄\x1b[0;31;41m░▒░▒░\x1b[0;37;40m \x1b[0;97;40m█\x1b[0;37;40m█\x1b[0;90;47m█\x1b[0;37;40m  \x1b[0;97;40m█\x1b[0;37;40m█ \x1b[0;31;40m▒▒▌\x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m          \x1b[0;97;40m█\x1b[0;37;40m█ \x1b[0;31;40m░▒▓▌\x1b[0;97;40m▀\x1b[0;97;47m▄\x1b[0;97;40m█\x1b[0;31;40m▐▓▌\x1b[0;97;40m█\x1b[0;37;40m█\x1b[0;90;47m▓\x1b[0;90;40m█\x1b[0;97;40m█\x1b[0;37;40m█ \x1b[0;31;40m▓▓▓\x1b[0;37;40m \x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m     \x1b[0;97;40m█\x1b[0;37;40m█\x1b[0;31;40m▐▓\x1b[0;31;41m▒▓\x1b[0;31;40m▌\x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m      \x1b[0m',
    '\x1b[0;97;40m▄▄▄▄▄▄▄▄▄▄█\x1b[0;37;40m▌\x1b[0;31;40m█▓▒▌\x1b[0;97;41m▄\x1b[0;97;47m▀\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;97;40m▄\x1b[0;97;47m▀\x1b[0;37;40m█ \x1b[0;31;40m▒▓▓█▄▀▀\x1b[0;97;40m▄▄\x1b[0;97;47m▀\x1b[0;37;40m▄\x1b[0;31;40m▀█▒▄\x1b[0;97;40m▀\x1b[0;97;47m▄\x1b[0;90;47m▀\x1b[0;90;40m▄\x1b[0;97;40m█\x1b[0;37;40m█ \x1b[0;31;40m▓▓▌\x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m          \x1b[0;97;40m▐\x1b[0;97;47m▌\x1b[0;37;40m▌ \x1b[0;31;40m░▒\x1b[0;31;41m▒░\x1b[0;31;40m▄▄▓▒▌\x1b[0;97;40m█\x1b[0;90;47m░▓\x1b[0;90;40m█\x1b[0;97;40m█\x1b[0;37;40m█ \x1b[0;31;40m▒▒▒\x1b[0;37;40m \x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m     \x1b[0;97;40m█\x1b[0;37;40m█\x1b[0;31;40m▐\x1b[0;31;41m░▒\x1b[0;31;40m▓▌\x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m      \x1b[0m',
    '\x1b[0;97;40m█\x1b[0;97;47m \x1b[0;37;40m \x1b[0;31;40m▄▄▄▄▄▄▄▄▄█▀▀\x1b[0;97;40m▄\x1b[0;97;47m▀\x1b[0;37;40m█\x1b[0;90;47m▄\x1b[0;90;40m▀\x1b[0;37;40m \x1b[0;97;40m█\x1b[0;97;47m \x1b[0;37;40m \x1b[0;31;40m░░\x1b[0;37;40m \x1b[0;97;40m▄▄\x1b[0;97;47m▀▀▀\x1b[0;37;40m█\x1b[0;90;47m▄\x1b[0;97;47m▀\x1b[0;97;40m▄\x1b[0;31;40m▀▒░\x1b[0;97;40m▄\x1b[0;97;47m▀ \x1b[0;90;47m▄\x1b[0;90;40m▀\x1b[0;97;40m█\x1b[0;37;40m█ \x1b[0;31;40m▓▓▌\x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m           \x1b[0;97;40m▀\x1b[0;97;47m▄\x1b[0;37;40m▄ \x1b[0;31;40m▀\x1b[0;31;41m░\x1b[0;31;40m█▀▀▒░\x1b[0;37;40m \x1b[0;97;40m█\x1b[0;97;47m \x1b[0;90;47m▓\x1b[0;90;40m█\x1b[0;97;40m█\x1b[0;97;47m \x1b[0;37;40m \x1b[0;31;40m░░░\x1b[0;37;40m \x1b[0;97;40m█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m     \x1b[0;97;40m█\x1b[0;37;40m█\x1b[0;31;40m▐\x1b[0;31;41m░░▒\x1b[0;31;40m▌\x1b[0;97;40m█\x1b[0;97;47m  \x1b[0;90;40m█\x1b[0;37;40m      \x1b[0m',
    '\x1b[0;97;40m█\x1b[0;97;47m▄\x1b[0;97;40m▄▄▄▄▄▄▄▄▄▄▄\x1b[0;97;47m▀▀\x1b[0;37;40m█\x1b[0;90;47m▄\x1b[0;90;40m▀\x1b[0;37;40m   \x1b[0;97;40m█\x1b[0;97;47m▄\x1b[0;97;40m▄▄▄\x1b[0;97;47m▀\x1b[0;37;40m█\x1b[0;90;47m▄▄\x1b[0;90;40m▀▀▀\x1b[0;37;40m   \x1b[0;97;40m▀▄\x1b[0;97;47m▀ \x1b[0;90;47m▄\x1b[0;90;40m▀\x1b[0;37;40m  \x1b[0;97;40m█\x1b[0;97;47m▄\x1b[0;97;40m▄▄▄▄█\x1b[0;37;40m█▀              \x1b[0;97;40m▀▀\x1b[0;97;47m▄\x1b[0;97;40m▄▄▄\x1b[0;97;47m▀\x1b[0;97;40m▄▄▄█\x1b[0;90;47m░\x1b[0;37;40m▀ \x1b[0;97;40m█\x1b[0;97;47m▄\x1b[0;97;40m▄▄▄▄▄█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m     \x1b[0;97;40m█\x1b[0;97;47m▄\x1b[0;97;40m▄▄▄▄▄█\x1b[0;37;40m██\x1b[0;90;40m█\x1b[0;37;40m      \x1b[0m',
)


# What everything else draws.
LINES: tuple[str, ...] = tuple(repaint(line) for line in _ORIGINAL)
