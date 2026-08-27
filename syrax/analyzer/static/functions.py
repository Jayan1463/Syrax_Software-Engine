from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from syrax.analyzer.static.python_ast import (
    FunctionInfo,
    PythonASTAnalyzer,
)


@dataclass(frozen=True)
class FunctionDefinition:
    """Normalized function definition."""

    file: str
    name: str
    qualified_name: str
    line: int
    column: int
    is_async: bool
    parameters: tuple[str, ...]
    decorators: tuple[str, ...]


class FunctionAnalyzer:
    """Extract functions and methods from Python source."""

    def __init__(self) -> None:
        self.ast_analyzer = PythonASTAnalyzer()

    def analyze(
        self,
        path: str | Path,
        relative_to: str | Path | None = None,
    ) -> list[FunctionDefinition]:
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
            for item in result.functions
        ]

    @staticmethod
    def _convert(item: FunctionInfo) -> FunctionDefinition:
        return FunctionDefinition(
            file=item.location.file,
            name=item.name,
            qualified_name=item.qualified_name,
            line=item.location.line,
            column=item.location.column,
            is_async=item.is_async,
            parameters=item.parameters,
            decorators=item.decorators,
        )