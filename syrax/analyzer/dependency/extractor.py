from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from syrax.analyzer.language.javascript import (
    JavaScriptLanguageAnalyzer,
)
from syrax.analyzer.language.python import (
    PythonLanguageAnalyzer,
)
from syrax.analyzer.language.typescript import (
    TypeScriptLanguageAnalyzer,
)


@dataclass(frozen=True, slots=True)
class Dependency:
    source_file: str
    target: str
    dependency_type: str


class DependencyExtractor:
    """Extract source-level dependencies."""

    def __init__(self) -> None:
        self.analyzers = (
            PythonLanguageAnalyzer(),
            TypeScriptLanguageAnalyzer(),
            JavaScriptLanguageAnalyzer(),
        )

    def extract(
        self,
        repository: str | Path,
    ) -> list[Dependency]:
        root = Path(repository).expanduser().resolve()

        if not root.is_dir():
            raise NotADirectoryError(str(root))

        dependencies: list[Dependency] = []

        for path in root.rglob("*"):
            if not path.is_file():
                continue

            analyzer = self._find_analyzer(path)

            if analyzer is None:
                continue

            try:
                result = analyzer.analyze(path)
            except (OSError, SyntaxError):
                continue

            for target in result.get("imports", []):
                dependencies.append(
                    Dependency(
                        source_file=path.relative_to(root).as_posix(),
                        target=target,
                        dependency_type="import",
                    )
                )

        return dependencies

    def _find_analyzer(self, path: Path):
        for analyzer in self.analyzers:
            if analyzer.supports(path):
                return analyzer

        return None