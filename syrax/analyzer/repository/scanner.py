from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable


DEFAULT_IGNORED_DIRECTORIES = {
    ".git",
    ".hg",
    ".svn",
    ".idea",
    ".vscode",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "dist",
    "build",
    "target",
    "coverage",
    ".next",
    ".nuxt",
}

DEFAULT_IGNORED_FILES = {
    ".DS_Store",
    "Thumbs.db",
}


@dataclass(frozen=True, slots=True)
class RepositoryFile:
    """A file discovered inside a repository."""

    path: Path
    relative_path: str
    extension: str
    size_bytes: int


@dataclass(slots=True)
class RepositoryScanResult:
    """Complete filesystem-level repository scan."""

    root: Path
    files: list[RepositoryFile] = field(default_factory=list)

    @property
    def file_count(self) -> int:
        return len(self.files)

    @property
    def extensions(self) -> dict[str, int]:
        counts: dict[str, int] = {}

        for file in self.files:
            extension = file.extension or "<no-extension>"
            counts[extension] = counts.get(extension, 0) + 1

        return dict(sorted(counts.items()))

    def files_by_extension(self, extension: str) -> list[RepositoryFile]:
        normalized = extension.lower()

        if normalized and not normalized.startswith("."):
            normalized = f".{normalized}"

        return [
            file
            for file in self.files
            if file.extension.lower() == normalized
        ]


class RepositoryScanner:
    """
    Walk a repository and collect source/configuration files.

    This class intentionally performs filesystem discovery only.
    Language-specific analysis belongs in the analyzer layer.
    """

    def __init__(
        self,
        ignored_directories: Iterable[str] | None = None,
        ignored_files: Iterable[str] | None = None,
    ) -> None:
        self.ignored_directories = (
            set(ignored_directories)
            if ignored_directories is not None
            else set(DEFAULT_IGNORED_DIRECTORIES)
        )

        self.ignored_files = (
            set(ignored_files)
            if ignored_files is not None
            else set(DEFAULT_IGNORED_FILES)
        )

    def scan(self, repository_path: str | Path) -> RepositoryScanResult:
        root = self._validate_repository(repository_path)

        files: list[RepositoryFile] = []

        for path in root.rglob("*"):
            if not path.is_file():
                continue

            if self._is_ignored(path, root):
                continue

            try:
                size = path.stat().st_size
            except OSError:
                continue

            relative_path = path.relative_to(root).as_posix()

            files.append(
                RepositoryFile(
                    path=path,
                    relative_path=relative_path,
                    extension=path.suffix.lower(),
                    size_bytes=size,
                )
            )

        files.sort(key=lambda item: item.relative_path)

        return RepositoryScanResult(
            root=root,
            files=files,
        )

    def _validate_repository(self, repository_path: str | Path) -> Path:
        path = Path(repository_path).expanduser().resolve()

        if not path.exists():
            raise FileNotFoundError(
                f"Repository does not exist: {path}"
            )

        if not path.is_dir():
            raise NotADirectoryError(
                f"Repository path is not a directory: {path}"
            )

        return path

    def _is_ignored(self, path: Path, root: Path) -> bool:
        relative_parts = path.relative_to(root).parts

        if any(
            part in self.ignored_directories
            for part in relative_parts[:-1]
        ):
            return True

        return path.name in self.ignored_files