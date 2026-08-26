from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class ConfigurationFile:
    path: str
    format: str


class ConfigurationAnalyzer:
    """Discover common configuration files."""

    EXTENSIONS = {
        ".yaml": "yaml",
        ".yml": "yaml",
        ".json": "json",
        ".toml": "toml",
        ".ini": "ini",
        ".cfg": "ini",
        ".conf": "config",
    }

    NAMES = {
        ".env": "dotenv",
        "Makefile": "make",
        "Dockerfile": "docker",
    }

    def analyze(
        self,
        repository: str | Path,
    ) -> list[ConfigurationFile]:
        root = Path(repository).expanduser().resolve()

        results: list[ConfigurationFile] = []

        for path in root.rglob("*"):
            if not path.is_file():
                continue

            fmt = self.NAMES.get(path.name)

            if fmt is None:
                fmt = self.EXTENSIONS.get(
                    path.suffix.lower()
                )

            if fmt is None:
                continue

            results.append(
                ConfigurationFile(
                    path=path.relative_to(root).as_posix(),
                    format=fmt,
                )
            )

        return sorted(
            results,
            key=lambda item: item.path,
        )