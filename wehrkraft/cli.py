from __future__ import annotations

import argparse
from pathlib import Path
import shlex
import subprocess
import sys
from typing import Callable, Sequence, TextIO

from wehrkraft import __version__
from wehrkraft.discovery import ScriptCommand, discover_scripts, get_default_root
from wehrkraft.screen import (
    Ansi,
    CLEAR_SCREEN_SEQ,
    render_options_menu,
    render_welcome_screen,
    should_use_color,
    style,
)

try:
    import readline
except ImportError:  # pragma: no cover - platform dependent
    readline = None  # type: ignore[assignment]


BUILTIN_COMMANDS = ("?", "help", "reload", "refresh", "clear", "exit", "quit")

ScriptRunner = Callable[[ScriptCommand, Sequence[str]], int]


def run_script(script: ScriptCommand, args: Sequence[str] = ()) -> int:
    """Execute a discovered Python script as a subprocess."""
    cmd = [sys.executable, str(script.path), *args]
    try:
        completed = subprocess.run(cmd, check=False)
        return completed.returncode
    except KeyboardInterrupt:
        print("", file=sys.stderr)
        return 130
    except OSError as exc:
        print(f"Error running {script.name}: {exc}", file=sys.stderr)
        return 1


class WehrkraftShell:
    """Interactive CLI shell for discovering and running Wehrkraft Python scripts."""

    def __init__(
        self,
        root: Path | None = None,
        color_mode: str = "auto",
        clear_on_start: bool = True,
        in_stream: TextIO | None = None,
        out_stream: TextIO | None = None,
        err_stream: TextIO | None = None,
        runner: ScriptRunner = run_script,
    ) -> None:
        self.root = (root if root is not None else get_default_root()).resolve()
        self.in_stream = in_stream if in_stream is not None else sys.stdin
        self.out_stream = out_stream if out_stream is not None else sys.stdout
        self.err_stream = err_stream if err_stream is not None else sys.stderr
        self.color = should_use_color(color_mode, stream=self.out_stream)
        self.clear_on_start = clear_on_start
        self.runner = runner
        self.scripts: list[ScriptCommand] = discover_scripts(self.root)

    def _is_interactive_tty(self) -> bool:
        return bool(
            hasattr(self.in_stream, "isatty")
            and self.in_stream.isatty()
            and hasattr(self.out_stream, "isatty")
            and self.out_stream.isatty()
        )

    def _write_out(self, text: str = "") -> None:
        self.out_stream.write(text + "\n")
        self.out_stream.flush()

    def _write_err(self, text: str) -> None:
        self.err_stream.write(text + "\n")
        self.err_stream.flush()

    def _clear_screen(self) -> None:
        if self._is_interactive_tty():
            self.out_stream.write(CLEAR_SCREEN_SEQ)
            self.out_stream.flush()

    def show_welcome(self, clear: bool = False) -> None:
        if clear:
            self._clear_screen()
        self._write_out(render_welcome_screen(color=self.color))
        self._write_out()

    def show_options(self) -> None:
        self._write_out(render_options_menu(self.scripts, color=self.color))
        self._write_out()

    def reload_scripts(self) -> None:
        self.scripts = discover_scripts(self.root)
        noun = "script" if len(self.scripts) == 1 else "scripts"
        msg = f"Reloaded {len(self.scripts)} {noun}."
        self._write_out(style(msg, self.color, Ansi.GREEN))

    def resolve_command(self, token: str) -> ScriptCommand | None:
        """Resolve a user command by script command name or relative path."""
        for script in self.scripts:
            if script.name == token:
                return script
        normalized = token.strip()
        for script in self.scripts:
            rel_no_ext = script.relative_path[:-3] if script.relative_path.endswith(".py") else script.relative_path
            if normalized in (script.relative_path, rel_no_ext):
                return script
        return None

    def _configure_readline(self) -> None:
        if readline is None or not self._is_interactive_tty():
            return

        def completer(text: str, state: int) -> str | None:
            candidates = sorted({*BUILTIN_COMMANDS, *(s.name for s in self.scripts)})
            matches = [item for item in candidates if item.startswith(text)]
            if state < len(matches):
                return matches[state]
            return None

        try:
            readline.set_completer(completer)
            doc = getattr(readline, "__doc__", "") or ""
            if "libedit" in doc:
                readline.parse_and_bind("bind ^I rl_complete")
            else:
                readline.parse_and_bind("tab: complete")
        except Exception:  # pragma: no cover - defensive across readline builds
            pass

    def _read_line(self) -> str | None:
        prompt_text = style("wehrkraft> ", self.color, Ansi.BOLD, Ansi.BRIGHT_CYAN)
        if self.in_stream is sys.stdin and self.out_stream is sys.stdout and self._is_interactive_tty():
            try:
                return input(prompt_text)
            except EOFError:
                self._write_out()
                return None
            except KeyboardInterrupt:
                self._write_out()
                return ""

        self.out_stream.write(prompt_text)
        self.out_stream.flush()
        line = self.in_stream.readline()
        if line == "":
            return None
        return line.rstrip("\r\n")

    def execute_line(self, line: str) -> tuple[bool, int]:
        """Execute a single shell line. Returns (should_continue, exit_code)."""
        stripped = line.strip()
        if not stripped:
            return True, 0

        try:
            tokens = shlex.split(stripped)
        except ValueError as exc:
            self._write_err(style(f"Error parsing command: {exc}", self.color, Ansi.BOLD, Ansi.RED))
            return True, 1

        if not tokens:
            return True, 0

        cmd, args = tokens[0], tokens[1:]

        if cmd in ("exit", "quit"):
            return False, 0

        if cmd in ("?", "help"):
            if args:
                target = self.resolve_command(args[0])
                if target is not None:
                    code = self.runner(target, ["--help"])
                    return True, code
                self._write_err(
                    style(
                        f'Unknown command: "{args[0]}". Enter "?" for more options.',
                        self.color,
                        Ansi.RED,
                    )
                )
                return True, 1
            self.show_options()
            return True, 0

        if cmd == "clear":
            self.show_welcome(clear=True)
            return True, 0

        if cmd in ("reload", "refresh"):
            self.reload_scripts()
            return True, 0

        script = self.resolve_command(cmd)
        if script is not None:
            code = self.runner(script, args)
            return True, code

        self._write_err(
            style(
                f'Unknown command: "{cmd}". Enter "?" for more options.',
                self.color,
                Ansi.RED,
            )
        )
        return True, 1

    def run(self) -> int:
        """Start the interactive Wehrkraft CLI loop."""
        self._configure_readline()
        self.show_welcome(clear=self.clear_on_start)

        while True:
            line = self._read_line()
            if line is None:
                return 0
            should_continue, _ = self.execute_line(line)
            if not should_continue:
                return 0


def _split_cli_argv(raw_argv: Sequence[str]) -> tuple[list[str], str | None, list[str]]:
    """Split global wehrkraft flags from an optional script command and its args."""
    wehrkraft_args: list[str] = []
    idx = 0
    total = len(raw_argv)
    while idx < total:
        token = raw_argv[idx]
        if token in ("--color", "--root"):
            wehrkraft_args.append(token)
            if idx + 1 < total:
                wehrkraft_args.append(raw_argv[idx + 1])
                idx += 2
            else:
                idx += 1
            continue
        if token.startswith("--color=") or token.startswith("--root="):
            wehrkraft_args.append(token)
            idx += 1
            continue
        if token in ("--no-clear", "--list", "-h", "--help", "-v", "--version"):
            wehrkraft_args.append(token)
            idx += 1
            continue
        if token.startswith("-"):
            wehrkraft_args.append(token)
            idx += 1
            continue
        return wehrkraft_args, token, list(raw_argv[idx + 1 :])
    return wehrkraft_args, None, []


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wehrkraft",
        description="Wehrkraft interactive CLI launcher for project Python scripts.",
    )
    parser.add_argument(
        "--color",
        choices=("auto", "always", "never"),
        default="auto",
        help="Color output mode (default: auto).",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Root directory to scan for Python scripts.",
    )
    parser.add_argument(
        "--no-clear",
        action="store_true",
        help="Do not clear the terminal when starting the interactive screen.",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List all discovered script commands and exit.",
    )
    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"wehrkraft {__version__}",
    )
    return parser


def main(
    argv: list[str] | None = None,
    *,
    in_stream: TextIO | None = None,
    out_stream: TextIO | None = None,
    err_stream: TextIO | None = None,
    runner: ScriptRunner = run_script,
) -> int:
    """Entry point for the `wehrkraft` CLI."""
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    wehrkraft_args, command, command_args = _split_cli_argv(raw_argv)

    parser = _build_parser()
    args = parser.parse_args(wehrkraft_args)

    shell = WehrkraftShell(
        root=args.root,
        color_mode=args.color,
        clear_on_start=not args.no_clear,
        in_stream=in_stream,
        out_stream=out_stream,
        err_stream=err_stream,
        runner=runner,
    )

    if args.list or command == "?":
        shell.show_options()
        return 0

    if command is not None:
        script = shell.resolve_command(command)
        if script is None:
            shell._write_err(
                style(
                    f'Unknown command: "{command}". Enter "?" for more options.',
                    shell.color,
                    Ansi.RED,
                )
            )
            return 1
        return runner(script, command_args)

    return shell.run()


def console_main() -> None:
    """Console script entry point registered in packaging metadata."""
    raise SystemExit(main())
