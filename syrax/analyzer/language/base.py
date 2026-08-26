from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any


class LanguageAnalyzer(ABC):
    """Base interface for language-specific analysis."""

    language: str

    @abstractmethod
    def supports(self, path: Path) -> bool:
        """Return whether this analyzer supports the file."""

    @abstractmethod
    def analyze(self, path: Path) -> dict[str, Any]:
        """Analyze a source file."""