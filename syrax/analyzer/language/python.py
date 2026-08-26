from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

from syrax.analyzer.language.base import LanguageAnalyzer


class PythonLanguageAnalyzer(LanguageAnalyzer):
    language = "Python"

    def supports(self, path: Path) -> bool:
        return path.suffix.lower() == ".py"

    def analyze(self, path: Path) -> dict[str, Any]:
        source = path.read_text(
            encoding="utf-8",
            errors="ignore",
        )

        tree = ast.parse(
            source,
            filename=str(path),
        )

        imports: list[str] = []
        functions: list[str] = []
        classes: list[str] = []

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(
                    alias.name
                    for alias in node.names
                )

            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imports.append(node.module)

            elif isinstance(
                node,
                (ast.FunctionDef, ast.AsyncFunctionDef),
            ):
                functions.append(node.name)

            elif isinstance(node, ast.ClassDef):
                classes.append(node.name)

        return {
            "language": self.language,
            "path": str(path),
            "imports": sorted(set(imports)),
            "functions": sorted(set(functions)),
            "classes": sorted(set(classes)),
        }