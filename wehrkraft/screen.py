from __future__ import annotations

import os
import sys
from typing import Sequence, TextIO

from wehrkraft import __version__
from wehrkraft.discovery import ScriptCommand


class Ansi:
    """ANSI escape sequences for terminal styling."""

    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    CYAN = "\033[36m"
    BRIGHT_BLACK = "\033[90m"
    BRIGHT_GREEN = "\033[92m"
    BRIGHT_CYAN = "\033[96m"
    BRIGHT_WHITE = "\033[97m"


CLEAR_SCREEN_SEQ = "\033[2J\033[H"


def should_use_color(mode: str = "auto", stream: TextIO | None = None) -> bool:
    """Return True when ANSI colors should be emitted for stream."""
    if mode == "always":
        return True
    if mode == "never":
        return False
    if "NO_COLOR" in os.environ:
        return False
    target = stream if stream is not None else sys.stdout
    return bool(hasattr(target, "isatty") and target.isatty())


def style(text: str, enabled: bool, *codes: str) -> str:
    """Wrap text with ANSI escape codes when enabled."""
    if not enabled or not codes:
        return text
    return f"{''.join(codes)}{text}{Ansi.RESET}"


def render_welcome_screen(color: bool = True) -> str:
    """Render the Wehrkraft startup screen."""
    title = "Wehrkraft"
    prompt_hint = 'Enter "?" for more options'
    version_tag = f"v{__version__}"
    inner_width = max(len(title), len(prompt_hint)) + 12

    top_border = "+" + "-" * inner_width + "+"
    empty_row = "|" + " " * inner_width + "|"

    lines = [
        style(top_border, color, Ansi.BRIGHT_CYAN),
        style(empty_row, color, Ansi.BRIGHT_CYAN),
        style("|", color, Ansi.BRIGHT_CYAN)
        + style(title.center(inner_width), color, Ansi.BOLD, Ansi.BRIGHT_WHITE)
        + style("|", color, Ansi.BRIGHT_CYAN),
        style("|", color, Ansi.BRIGHT_CYAN)
        + style(version_tag.center(inner_width), color, Ansi.DIM, Ansi.CYAN)
        + style("|", color, Ansi.BRIGHT_CYAN),
        style(empty_row, color, Ansi.BRIGHT_CYAN),
        style("|", color, Ansi.BRIGHT_CYAN)
        + style(prompt_hint.center(inner_width), color, Ansi.BRIGHT_GREEN)
        + style("|", color, Ansi.BRIGHT_CYAN),
        style(empty_row, color, Ansi.BRIGHT_CYAN),
        style(top_border, color, Ansi.BRIGHT_CYAN),
    ]
    return "\n".join(lines)


def render_options_menu(scripts: Sequence[ScriptCommand], color: bool = True) -> str:
    """Render the `?` help screen listing all discovered Python scripts as commands."""
    lines: list[str] = [
        style("Wehrkraft Commands", color, Ansi.BOLD, Ansi.BRIGHT_CYAN),
        "",
        style("Available Scripts:", color, Ansi.BOLD, Ansi.BRIGHT_WHITE),
    ]

    if not scripts:
        lines.append(style("  No runnable Python scripts found.", color, Ansi.YELLOW))
    else:
        name_width = max(12, max(len(item.name) for item in scripts))
        desc_width = max(16, min(48, max(len(item.description) for item in scripts)))

        header = (
            "  "
            + style(f"{'Command':<{name_width}}", color, Ansi.BOLD, Ansi.CYAN)
            + "  "
            + style(f"{'Description':<{desc_width}}", color, Ansi.BOLD, Ansi.CYAN)
            + "  "
            + style("Script", color, Ansi.BOLD, Ansi.CYAN)
        )
        divider = "  " + style("-" * (name_width + desc_width + 24), color, Ansi.BRIGHT_BLACK)
        lines.append(header)
        lines.append(divider)

        for item in scripts:
            desc = item.description
            if len(desc) > desc_width:
                desc = desc[: desc_width - 3] + "..."
            row = (
                "  "
                + style(f"{item.name:<{name_width}}", color, Ansi.BOLD, Ansi.BRIGHT_GREEN)
                + "  "
                + style(f"{desc:<{desc_width}}", color, Ansi.BRIGHT_WHITE)
                + "  "
                + style(item.relative_path, color, Ansi.DIM, Ansi.CYAN)
            )
            lines.append(row)

        example_cmd = scripts[0].name
        lines.append("")
        lines.append(
            style("  Usage: ", color, Ansi.BOLD, Ansi.CYAN)
            + style(f"{example_cmd} [args...]", color, Ansi.BRIGHT_WHITE)
            + style(f"   (try: {example_cmd} --help)", color, Ansi.BRIGHT_BLACK)
        )

    builtins = [
        ("?, help", "Show this list of commands"),
        ("? <command>", "Show help (--help) for a script command"),
        ("reload", "Re-scan the project for Python scripts"),
        ("clear", "Clear the screen and redraw the Wehrkraft screen"),
        ("exit, quit", "Exit Wehrkraft"),
    ]
    builtin_width = max(len(cmd) for cmd, _ in builtins)

    lines.extend(
        [
            "",
            style("Built-in Options:", color, Ansi.BOLD, Ansi.BRIGHT_WHITE),
        ]
    )
    for cmd, desc in builtins:
        lines.append(
            "  "
            + style(f"{cmd:<{builtin_width}}", color, Ansi.YELLOW)
            + "  "
            + style(desc, color, Ansi.BRIGHT_WHITE)
        )

    return "\n".join(lines)
