from __future__ import annotations

from pathlib import Path

from syrax.analyzer.language.javascript import (
    JavaScriptLanguageAnalyzer,
)


class TypeScriptLanguageAnalyzer(JavaScriptLanguageAnalyzer):
    language = "TypeScript"

    def supports(self, path: Path) -> bool:
        return path.suffix.lower() in {".ts", ".tsx"}