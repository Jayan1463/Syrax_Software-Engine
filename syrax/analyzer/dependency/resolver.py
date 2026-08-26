from __future__ import annotations

from pathlib import Path


class DependencyResolver:
    """Resolve an import-like target to a repository path when possible."""

    PYTHON_EXTENSIONS = (".py",)

    def resolve(
        self,
        repository: str | Path,
        target: str,
    ) -> Path | None:
        root = Path(repository).expanduser().resolve()

        if not root.is_dir():
            raise NotADirectoryError(str(root))

        module_path = Path(
            *target.split(".")
        )

        candidates = [
            root / f"{module_path}.py",
            root / module_path / "__init__.py",
        ]

        for candidate in candidates:
            if candidate.is_file():
                return candidate

        return None