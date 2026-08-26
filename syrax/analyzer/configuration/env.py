from __future__ import annotations

import re
from pathlib import Path


ENV_REFERENCE_PATTERN = re.compile(
    r"""
    (?:
        os\.getenv
        |
        os\.environ(?:\.get)? 
        |
        process\.env
    )
    [\s(\[\"']*
    ([A-Z][A-Z0-9_]*)
    """,
    re.VERBOSE,
)


class EnvironmentAnalyzer:
    """Find environment-variable references in source files."""

    SOURCE_EXTENSIONS = {
        ".py",
        ".js",
        ".jsx",
        ".ts",
        ".tsx",
    }

    def analyze(self, repository: str | Path) -> dict[str, list[str]]:
        root = Path(repository).expanduser().resolve()

        results: dict[str, list[str]] = {}

        for path in root.rglob("*"):
            if not path.is_file():
                continue

            if path.suffix.lower() not in self.SOURCE_EXTENSIONS:
                continue

            try:
                content = path.read_text(
                    encoding="utf-8",
                    errors="ignore",
                )
            except OSError:
                continue

            for variable in ENV_REFERENCE_PATTERN.findall(content):
                results.setdefault(
                    variable,
                    [],
                ).append(
                    path.relative_to(root).as_posix()
                )

        return results