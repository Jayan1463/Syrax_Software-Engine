from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any


class StaticAnalyzer(ABC):
    """Base interface for static source-code analyzers."""

    @abstractmethod
    def supports(self, path: Path) -> bool:
        """Return True when this analyzer can process the file."""

    @abstractmethod
    def analyze(self, path: Path) -> Any:
        """Analyze a source file."""