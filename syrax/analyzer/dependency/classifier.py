from __future__ import annotations

from enum import StrEnum


class DependencyCategory(StrEnum):
    STANDARD_LIBRARY = "standard_library"
    INTERNAL = "internal"
    EXTERNAL = "external"
    UNKNOWN = "unknown"


PYTHON_STANDARD_LIBRARY = {
    "abc",
    "ast",
    "asyncio",
    "collections",
    "contextlib",
    "dataclasses",
    "datetime",
    "functools",
    "hashlib",
    "http",
    "itertools",
    "json",
    "logging",
    "math",
    "os",
    "pathlib",
    "re",
    "subprocess",
    "sys",
    "time",
    "typing",
    "uuid",
}


class DependencyClassifier:
    """Classify dependencies into broad categories."""

    def classify(
        self,
        target: str,
        internal_modules: set[str] | None = None,
    ) -> DependencyCategory:
        internal_modules = internal_modules or set()

        root = target.split(".", maxsplit=1)[0]

        if target in internal_modules or root in internal_modules:
            return DependencyCategory.INTERNAL

        if root in PYTHON_STANDARD_LIBRARY:
            return DependencyCategory.STANDARD_LIBRARY

        if target.startswith((".", "/")):
            return DependencyCategory.INTERNAL

        return DependencyCategory.EXTERNAL