from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from syrax.analyzer.static.python_ast import (
    ImportInfo,
    PythonASTAnalyzer,
)


@dataclass(frozen=True)
class ImportDependency:
    """Normalized import dependency."""

    file: str
    module: str
    imported_name: str | None
    alias: str | None
    line: int


class ImportAnalyzer:
    """Analyze imports in Python files."""

    def __init__(self) -> None:
        self.ast_analyzer = PythonASTAnalyzer()

    def analyze(
        self,
        path: str | Path,
        relative_to: str | Path | None = None,
    ) -> list[ImportDependency]:
        file_path = Path(path).resolve()

        if not file_path.is_file():
            raise FileNotFoundError(str(file_path))

        root = (
            Path(relative_to).resolve()
            if relative_to is not None
            else None
        )

        result = self.ast_analyzer.analyze(
            file_path,
            relative_to=root,
        )

        return [
            self._convert(item)
            for item in result.imports
        ]

    @staticmethod
    def _convert(item: ImportInfo) -> ImportDependency:
        return ImportDependency(
            file=item.location.file,
            module=item.module,
            imported_name=item.imported_name,
            alias=item.alias,
            line=item.location.line,
        )