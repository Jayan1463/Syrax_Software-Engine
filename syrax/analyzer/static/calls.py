from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class CallSite:
    """A function call discovered in source code."""

    file: str
    caller: str
    callee: str
    line: int
    column: int


class PythonCallAnalyzer:
    """Extract function-call relationships from Python source."""

    def analyze(
        self,
        path: str | Path,
        relative_to: str | Path | None = None,
    ) -> list[CallSite]:
        file_path = Path(path).resolve()

        if not file_path.is_file():
            raise FileNotFoundError(str(file_path))

        source = file_path.read_text(
            encoding="utf-8",
            errors="strict",
        )

        tree = ast.parse(
            source,
            filename=str(file_path),
        )

        file_name = (
            file_path.relative_to(
                Path(relative_to).resolve()
            ).as_posix()
            if relative_to is not None
            else str(file_path)
        )

        calls: list[CallSite] = []

        self._walk_scope(
            tree,
            file_name,
            calls,
            current_scope="<module>",
        )

        return calls

    def _walk_scope(
        self,
        node: ast.AST,
        file_name: str,
        calls: list[CallSite],
        current_scope: str,
    ) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(
                child,
                (ast.FunctionDef, ast.AsyncFunctionDef),
            ):
                scope = (
                    child.name
                    if current_scope == "<module>"
                    else f"{current_scope}.{child.name}"
                )

                self._extract_calls(
                    child,
                    file_name,
                    calls,
                    caller=scope,
                )

                self._walk_scope(
                    child,
                    file_name,
                    calls,
                    current_scope=scope,
                )

            elif isinstance(child, ast.ClassDef):
                scope = (
                    child.name
                    if current_scope == "<module>"
                    else f"{current_scope}.{child.name}"
                )

                self._walk_scope(
                    child,
                    file_name,
                    calls,
                    current_scope=scope,
                )

    def _extract_calls(
        self,
        function_node: ast.AST,
        file_name: str,
        calls: list[CallSite],
        caller: str,
    ) -> None:
        for node in ast.walk(function_node):
            if not isinstance(node, ast.Call):
                continue

            callee = self._expression_name(node.func)

            calls.append(
                CallSite(
                    file=file_name,
                    caller=caller,
                    callee=callee,
                    line=getattr(node, "lineno", 1),
                    column=getattr(node, "col_offset", 0),
                )
            )

    @staticmethod
    def _expression_name(node: ast.AST) -> str:
        if isinstance(node, ast.Name):
            return node.id

        if isinstance(node, ast.Attribute):
            parts: list[str] = []

            current: ast.AST | None = node

            while isinstance(current, ast.Attribute):
                parts.append(current.attr)
                current = current.value

            if isinstance(current, ast.Name):
                parts.append(current.id)

            return ".".join(reversed(parts))

        if isinstance(node, ast.Call):
            return PythonCallAnalyzer._expression_name(
                node.func
            )

        return ast.unparse(node)