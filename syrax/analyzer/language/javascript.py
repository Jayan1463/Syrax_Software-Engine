from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from syrax.analyzer.language.base import LanguageAnalyzer


IMPORT_PATTERNS = (
    re.compile(r"""import\s+.*?\s+from\s+["']([^"']+)["']"""),
    re.compile(r"""require\(\s*["']([^"']+)["']\s*\)"""),
)


class JavaScriptLanguageAnalyzer(LanguageAnalyzer):
    language = "JavaScript"

    def supports(self, path: Path) -> bool:
        return path.suffix.lower() in {".js", ".jsx"}

    def analyze(self, path: Path) -> dict[str, Any]:
        source = path.read_text(
            encoding="utf-8",
            errors="ignore",
        )

        imports: set[str] = set()

        for pattern in IMPORT_PATTERNS:
            imports.update(
                pattern.findall(source)
            )

        functions = set(
            re.findall(
                r"\bfunction\s+([A-Za-z_$][\w$]*)\s*\(",
                source,
            )
        )

        return {
            "language": self.language,
            "path": str(path),
            "imports": sorted(imports),
            "functions": sorted(functions),
        }