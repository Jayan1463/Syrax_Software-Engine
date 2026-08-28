from __future__ import annotations

from pathlib import Path
from syrax.analyzer.configuration.config import (
    ConfigurationAnalyzer,
    EnvironmentVariableReference,
)


class EnvironmentAnalyzer:
    """Find environment-variable references in source files."""

    def __init__(self) -> None:
        self.configuration_analyzer = ConfigurationAnalyzer()

    def analyze(
        self,
        repository: str | Path,
    ) -> list[EnvironmentVariableReference]:
        return list(
            self.configuration_analyzer.analyze(
                repository
            ).environment_variables
        )
