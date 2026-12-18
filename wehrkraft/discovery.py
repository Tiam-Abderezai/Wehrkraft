from __future__ import annotations

import ast
from dataclasses import dataclass
import os
from pathlib import Path
from typing import Iterable

IGNORED_DIRS = frozenset(
    {
        "__pycache__",
        "build",
        "dist",
        "env",
        "node_modules",
        "test",
        "tests",
        "venv",
        "wehrkraft",
    }
)

IGNORED_FILES = frozenset(
    {
        "__init__.py",
        "__main__.py",
        "conftest.py",
        "setup.py",
    }
)

GENERIC_STEMS = frozenset({"app", "cli", "main", "run"})


@dataclass(frozen=True)
class ScriptCommand:
    """Metadata for a discovered runnable Python script."""

    name: str
    path: Path
    relative_path: str
    description: str


def get_default_root() -> Path:
    """Return the root directory used to discover Python scripts."""
    env_root = os.environ.get("WEHRKRAFT_ROOT")
    if env_root:
        return Path(env_root).expanduser().resolve()
    package_root = Path(__file__).resolve().parent.parent
    if package_root.name in ("site-packages", "dist-packages"):
        return Path.cwd().resolve()
    return package_root


def _is_main_guard(node: ast.AST) -> bool:
    """Return True when node is an `if __name__ == '__main__':` statement."""
    if not isinstance(node, ast.If):
        return False
    test = node.test
    if not isinstance(test, ast.Compare):
        return False
    if len(test.ops) != 1 or not isinstance(test.ops[0], ast.Eq):
        return False
    if len(test.comparators) != 1:
        return False

    left = test.left
    right = test.comparators[0]

    def _is_name_dunder(expr: ast.AST) -> bool:
        return isinstance(expr, ast.Name) and expr.id == "__name__"

    def _is_main_literal(expr: ast.AST) -> bool:
        return isinstance(expr, ast.Constant) and expr.value == "__main__"

    return (_is_name_dunder(left) and _is_main_literal(right)) or (
        _is_main_literal(left) and _is_name_dunder(right)
    )


def _has_python_shebang(source: str) -> bool:
    first_line = source.splitlines()[0] if source else ""
    return first_line.startswith("#!") and "python" in first_line.lower()


def _extract_argparse_description(tree: ast.Module) -> str | None:
    """Find a literal description passed to argparse.ArgumentParser(...)."""
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        func_name: str | None = None
        if isinstance(func, ast.Name):
            func_name = func.id
        elif isinstance(func, ast.Attribute):
            func_name = func.attr
        if func_name != "ArgumentParser":
            continue
        for kw in node.keywords:
            if kw.arg == "description" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                text = _first_line(kw.value.value)
                if text:
                    return text
    return None


def _extract_main_docstring(tree: ast.Module) -> str | None:
    """Return the first line of `def main(...)`'s docstring if present."""
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "main":
            doc = ast.get_docstring(node)
            if doc:
                text = _first_line(doc)
                if text:
                    return text
    return None


def _first_line(text: str) -> str:
    for line in text.splitlines():
        cleaned = line.strip()
        if cleaned:
            return cleaned
    return ""


def inspect_script(path: Path, root: Path) -> tuple[bool, str]:
    """Return (is_runnable, description) for a Python file using safe AST inspection."""
    try:
        source = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False, ""

    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError:
        return False, ""

    has_main_guard = any(_is_main_guard(stmt) for stmt in tree.body)
    is_runnable = has_main_guard or _has_python_shebang(source)
    if not is_runnable:
        return False, ""

    relative_path = path.relative_to(root).as_posix()
    module_doc = ast.get_docstring(tree)
    if module_doc:
        first = _first_line(module_doc)
        if first:
            return True, first

    argparse_desc = _extract_argparse_description(tree)
    if argparse_desc:
        return True, argparse_desc

    main_doc = _extract_main_docstring(tree)
    if main_doc:
        return True, main_doc

    return True, f"Run {relative_path}"


def _should_skip_dir(name: str) -> bool:
    return name.startswith(".") or name in IGNORED_DIRS or name.endswith(".egg-info")


def _should_skip_file(name: str) -> bool:
    if not name.endswith(".py"):
        return True
    if name.startswith(".") or name in IGNORED_FILES:
        return True
    if name.startswith("test_") or name.endswith("_test.py"):
        return True
    return False


def _iter_python_files(root: Path) -> Iterable[Path]:
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not _should_skip_dir(d))
        for filename in sorted(filenames):
            if _should_skip_file(filename):
                continue
            yield Path(dirpath) / filename


def _candidate_name(relative: Path) -> str:
    stem = relative.stem
    if stem in GENERIC_STEMS and len(relative.parts) > 1:
        return relative.parent.name
    return stem


def discover_scripts(root: Path | None = None) -> list[ScriptCommand]:
    """Discover all runnable Python scripts under root as CLI commands."""
    base = (root if root is not None else get_default_root()).resolve()
    if not base.exists() or not base.is_dir():
        return []

    raw_entries: list[tuple[str, Path, Path, str]] = []
    for file_path in _iter_python_files(base):
        is_runnable, description = inspect_script(file_path, base)
        if not is_runnable:
            continue
        rel = file_path.relative_to(base)
        raw_entries.append((_candidate_name(rel), file_path, rel, description))

    name_counts: dict[str, int] = {}
    for candidate, _, _, _ in raw_entries:
        name_counts[candidate] = name_counts.get(candidate, 0) + 1

    commands: list[ScriptCommand] = []
    for candidate, file_path, rel, description in raw_entries:
        if name_counts[candidate] > 1:
            cmd_name = rel.with_suffix("").as_posix()
        else:
            cmd_name = candidate
        commands.append(
            ScriptCommand(
                name=cmd_name,
                path=file_path,
                relative_path=rel.as_posix(),
                description=description,
            )
        )

    commands.sort(key=lambda item: item.name.lower())
    return commands
