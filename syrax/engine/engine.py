from __future__ import annotations

from pathlib import Path
from typing import Any

from syrax.engine.analysis import RepositoryAnalysisService


class SyraxEngine:
    """
    Main public interface to the Syrax intelligence engine.

    Interfaces such as REST, MCP, and CLI should depend on this class
    rather than directly coupling themselves to internal analyzers.
    """

    def __init__(self) -> None:
        self.repository_analysis = RepositoryAnalysisService()

    def analyze_repository(
        self,
        repository: str | Path,
    ) -> dict[str, Any]:
        return self.repository_analysis.analyze(
            repository
        )