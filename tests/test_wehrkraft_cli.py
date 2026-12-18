from __future__ import annotations

import io
from pathlib import Path
import tempfile
import unittest

from wehrkraft.cli import WehrkraftShell, main
from wehrkraft.discovery import ScriptCommand, discover_scripts
from wehrkraft.screen import Ansi, render_options_menu, render_welcome_screen


class TestScriptDiscovery(unittest.TestCase):
    def test_discovers_repo_scripts_and_excludes_libraries_and_tests(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        scripts = discover_scripts(repo_root)
        names = [s.name for s in scripts]
        rel_paths = [s.relative_path for s in scripts]

        self.assertIn("scanner", names)
        self.assertIn("net_scanner/scanner.py", rel_paths)
        scanner_cmd = next(s for s in scripts if s.name == "scanner")
        self.assertEqual(scanner_cmd.description, "Scan a local subnet.")

        for rel in rel_paths:
            self.assertNotIn("netlib/", rel)
            self.assertNotIn("tests/", rel)
            self.assertNotIn("wehrkraft/", rel)
            self.assertNotEqual(rel, "setup.py")

    def test_dynamic_discovery_descriptions_and_collisions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # Script with module docstring + main guard
            (root / "ping_tool.py").write_text(
                '"""Ping hosts quickly.\nMore details."""\n\nif __name__ == "__main__":\n    pass\n',
                encoding="utf-8",
            )

            # Script with shebang only + main() docstring
            (root / "shebang_tool.py").write_text(
                '#!/usr/bin/env python3\ndef main():\n    """Run shebang utility."""\n    pass\nmain()\n',
                encoding="utf-8",
            )

            # Helper module (no main guard, no shebang) -> ignored
            (root / "helper.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")

            # Test file -> ignored
            (root / "test_ping_tool.py").write_text(
                'if __name__ == "__main__":\n    pass\n',
                encoding="utf-8",
            )

            # Generic main.py in a subfolder -> uses parent folder name
            (root / "port_knock").mkdir()
            (root / "port_knock" / "main.py").write_text(
                'if __name__ == "__main__":\n    pass\n',
                encoding="utf-8",
            )

            # Colliding stems -> disambiguated by relative path
            (root / "alpha").mkdir()
            (root / "beta").mkdir()
            (root / "alpha" / "probe.py").write_text(
                'if __name__ == "__main__":\n    pass\n',
                encoding="utf-8",
            )
            (root / "beta" / "probe.py").write_text(
                'if __name__ == "__main__":\n    pass\n',
                encoding="utf-8",
            )

            scripts = discover_scripts(root)
            by_name = {s.name: s for s in scripts}

            self.assertEqual(
                set(by_name),
                {"ping_tool", "shebang_tool", "port_knock", "alpha/probe", "beta/probe"},
            )
            self.assertEqual(by_name["ping_tool"].description, "Ping hosts quickly.")
            self.assertEqual(by_name["shebang_tool"].description, "Run shebang utility.")
            self.assertEqual(by_name["port_knock"].description, "Run port_knock/main.py")


class TestScreenRendering(unittest.TestCase):
    def test_welcome_screen_contains_title_and_prompt(self) -> None:
        plain = render_welcome_screen(color=False)
        self.assertIn("Wehrkraft", plain)
        self.assertIn('Enter "?" for more options', plain)
        self.assertNotIn("\033[", plain)

        colored = render_welcome_screen(color=True)
        self.assertIn("Wehrkraft", colored)
        self.assertIn('Enter "?" for more options', colored)
        self.assertIn(Ansi.BRIGHT_CYAN, colored)

    def test_options_menu_lists_scripts(self) -> None:
        scripts = [
            ScriptCommand(
                name="scanner",
                path=Path("/repo/net_scanner/scanner.py"),
                relative_path="net_scanner/scanner.py",
                description="Scan a local subnet.",
            )
        ]
        rendered = render_options_menu(scripts, color=False)
        self.assertIn("scanner", rendered)
        self.assertIn("Scan a local subnet.", rendered)
        self.assertIn("net_scanner/scanner.py", rendered)
        self.assertIn("exit, quit", rendered)


class TestWehrkraftCli(unittest.TestCase):
    def test_interactive_screen_question_mark_and_command_execution(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        recorded: list[tuple[str, list[str]]] = []

        def fake_runner(script: ScriptCommand, args: list[str] | tuple[str, ...]) -> int:
            recorded.append((script.name, list(args)))
            return 0

        in_stream = io.StringIO('?\nscanner --no-ports -s 192.168.1.0/24\n? scanner\nreload\nexit\n')
        out_stream = io.StringIO()
        err_stream = io.StringIO()

        shell = WehrkraftShell(
            root=repo_root,
            color_mode="never",
            clear_on_start=False,
            in_stream=in_stream,
            out_stream=out_stream,
            err_stream=err_stream,
            runner=fake_runner,
        )
        code = shell.run()

        self.assertEqual(code, 0)
        output = out_stream.getvalue()
        self.assertIn("Wehrkraft", output)
        self.assertIn('Enter "?" for more options', output)
        self.assertIn("scanner", output)
        self.assertIn("net_scanner/scanner.py", output)
        self.assertIn("Reloaded", output)
        self.assertEqual(err_stream.getvalue(), "")
        self.assertEqual(
            recorded,
            [
                ("scanner", ["--no-ports", "-s", "192.168.1.0/24"]),
                ("scanner", ["--help"]),
            ],
        )

    def test_unknown_command_shows_hint(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        out_stream = io.StringIO()
        err_stream = io.StringIO()
        in_stream = io.StringIO("nonexistent\nquit\n")

        shell = WehrkraftShell(
            root=repo_root,
            color_mode="never",
            clear_on_start=False,
            in_stream=in_stream,
            out_stream=out_stream,
            err_stream=err_stream,
        )
        code = shell.run()

        self.assertEqual(code, 0)
        self.assertIn('Unknown command: "nonexistent"', err_stream.getvalue())
        self.assertIn('Enter "?" for more options', err_stream.getvalue())

    def test_direct_cli_invocation_and_arg_forwarding(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        recorded: list[tuple[str, list[str]]] = []

        def fake_runner(script: ScriptCommand, args: list[str] | tuple[str, ...]) -> int:
            recorded.append((script.name, list(args)))
            return 0

        out_stream = io.StringIO()
        err_stream = io.StringIO()
        code = main(
            ["--root", str(repo_root), "--color", "never", "scanner", "--help"],
            out_stream=out_stream,
            err_stream=err_stream,
            runner=fake_runner,
        )
        self.assertEqual(code, 0)
        self.assertEqual(recorded, [("scanner", ["--help"])])

        # `wehrkraft ?` lists commands
        list_out = io.StringIO()
        code_q = main(
            ["--root", str(repo_root), "--color", "never", "?"],
            out_stream=list_out,
            err_stream=err_stream,
        )
        self.assertEqual(code_q, 0)
        self.assertIn("scanner", list_out.getvalue())
        self.assertIn("net_scanner/scanner.py", list_out.getvalue())

    def test_real_subprocess_execution_of_discovered_script(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "greeter.py").write_text(
                '"""Greet user."""\nimport sys\nif __name__ == "__main__":\n    print("hello", " ".join(sys.argv[1:]))\n',
                encoding="utf-8",
            )
            code = main(["--root", str(root), "--color", "never", "greeter", "world"])
            self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
