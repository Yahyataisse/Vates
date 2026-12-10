"""Local tool/plugin system with strict sandboxing and privacy defaults."""

from __future__ import annotations

import ast
import math
import operator
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from vates.core.config import ConfigManager

SAFE_OPS: dict[type[ast.AST], Callable[..., Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}

SAFE_MATH_FUNCS: dict[str, Any] = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log,
    "log10": math.log10,
    "exp": math.exp,
    "pi": math.pi,
    "e": math.e,
}

FORBIDDEN_CODE_MODULES = {
    "os",
    "sys",
    "subprocess",
    "socket",
    "http",
    "urllib",
    "requests",
    "httpx",
    "ctypes",
    "importlib",
    "shutil",
    "pathlib",
    "pty",
    "multiprocessing",
}


def safe_calculate(expression: str) -> str:
    """Safely evaluate an arithmetic/math expression using AST (never eval)."""

    def _eval(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.Name) and node.id in SAFE_MATH_FUNCS:
            val = SAFE_MATH_FUNCS[node.id]
            if isinstance(val, (int, float)):
                return float(val)
            raise ValueError(f"'{node.id}' must be called as a function.")
        if isinstance(node, ast.BinOp) and type(node.op) in SAFE_OPS:
            if isinstance(node.op, ast.Pow):
                right = _eval(node.right)
                if abs(right) > 1000:
                    raise ValueError("Exponent too large.")
            return float(SAFE_OPS[type(node.op)](_eval(node.left), _eval(node.right)))
        if isinstance(node, ast.UnaryOp) and type(node.op) in SAFE_OPS:
            return float(SAFE_OPS[type(node.op)](_eval(node.operand)))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            fn = SAFE_MATH_FUNCS.get(node.func.id)
            if callable(fn):
                args = [_eval(a) for a in node.args]
                return float(fn(*args))
        raise ValueError(f"Unsupported expression construct: {ast.dump(node)}")

    tree = ast.parse(expression.strip(), mode="eval")
    result = _eval(tree)
    if result.is_integer():
        return str(int(result))
    return f"{result:.8g}"


def _validate_sandboxed_python(code: str) -> None:
    tree = ast.parse(code)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in FORBIDDEN_CODE_MODULES:
                    raise ValueError(f"Import of '{root}' is blocked in sandbox mode.")
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in FORBIDDEN_CODE_MODULES:
                raise ValueError(f"Import from '{root}' is blocked in sandbox mode.")
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"eval", "exec", "compile", "__import__", "open", "input"}
        ):
            raise ValueError(f"Call to '{node.func.id}()' is blocked in sandbox mode.")


def run_sandboxed_python(code: str, timeout_s: int = 4) -> str:
    """Execute pure-computation Python code in an isolated temp directory subprocess."""
    _validate_sandboxed_python(code)
    with tempfile.TemporaryDirectory(prefix="vates_sandbox_") as tmpdir:
        script = Path(tmpdir) / "snippet.py"
        script.write_text(code, encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, "-I", "-S", str(script)],
            cwd=tmpdir,
            env={"PATH": "", "PYTHONNOUSERSITE": "1"},
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        if proc.returncode != 0:
            return f"Exit code {proc.returncode}:\n{err or out}"
        return out or "(no output)"


@dataclass
class PluginTool:
    name: str
    description: str
    enabled_by_default: bool
    requires_network: bool
    runner: Callable[[str], str]


class PluginManager:
    """Registry and executor for Vates local plugins."""

    def __init__(self, config: ConfigManager) -> None:
        self.config = config
        self.tools: dict[str, PluginTool] = {
            "calculator": PluginTool(
                name="calculator",
                description="Safe AST mathematical expression evaluator.",
                enabled_by_default=True,
                requires_network=False,
                runner=safe_calculate,
            ),
            "code_runner": PluginTool(
                name="code_runner",
                description="Sandboxed Python snippet runner (no filesystem/network access).",
                enabled_by_default=True,
                requires_network=False,
                runner=run_sandboxed_python,
            ),
            "file_reader": PluginTool(
                name="file_reader",
                description="Read UTF-8 files strictly inside ~/.vates/rag_docs.",
                enabled_by_default=True,
                requires_network=False,
                runner=self._read_scoped_file,
            ),
            "web_search": PluginTool(
                name="web_search",
                description="Optional web summary lookup (disabled by default for offline privacy).",
                enabled_by_default=False,
                requires_network=True,
                runner=self._web_search,
            ),
        }

    def _read_scoped_file(self, filename: str) -> str:
        root = self.config.rag_dir.resolve()
        target = (root / Path(filename).name).resolve()
        if not str(target).startswith(str(root)) or not target.exists():
            raise FileNotFoundError(f"File '{filename}' not found in {root}.")
        return target.read_text(encoding="utf-8", errors="replace")[:8000]

    def _web_search(self, query: str) -> str:
        if not self.config.settings.allow_web_search_plugin:
            raise PermissionError(
                "Web search plugin is disabled in Settings to keep Vates strictly offline."
            )
        with httpx.Client(timeout=8.0) as client:
            resp = client.get(
                "https://api.duckduckgo.com/",
                params={"q": query, "format": "json", "no_html": "1"},
            )
            resp.raise_for_status()
            data = resp.json()
        abstract = data.get("AbstractText") or ""
        related = [r.get("Text", "") for r in (data.get("RelatedTopics") or [])[:4] if isinstance(r, dict)]
        parts = [p for p in [abstract, *related] if p]
        return "\n".join(parts) or "No instant summary results found."

    def list_plugins(self) -> list[dict[str, Any]]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "requires_network": t.requires_network,
                "enabled": (
                    self.config.settings.allow_web_search_plugin
                    if t.name == "web_search"
                    else t.enabled_by_default
                ),
            }
            for t in self.tools.values()
        ]

    def run(self, name: str, arg: str) -> str:
        if name not in self.tools:
            raise KeyError(f"Unknown plugin '{name}'.")
        return self.tools[name].runner(arg)
