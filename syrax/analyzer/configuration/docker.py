from __future__ import annotations

from pathlib import Path
from syrax.analyzer.configuration.config import (
    ConfigurationAnalyzer,
    ServiceConfiguration,
)


class DockerConfigurationAnalyzer:
    """Discover Docker and Compose configuration files."""

    DOCKER_FILENAMES = {
        "Dockerfile",
        "docker-compose.yml",
        "docker-compose.yaml",
        "compose.yml",
        "compose.yaml",
    }

    def analyze(
        self,
        repository: str | Path,
    ) -> list[ServiceConfiguration]:
        return [
            service
            for service in ConfigurationAnalyzer()
            .analyze(repository)
            .services
            if service.source
            in {
                "dockerfile",
                "docker-compose",
            }
        ]

    def discover_files(self, repository: str | Path) -> list[str]:
        root = Path(repository).expanduser().resolve()

        if not root.is_dir():
            raise NotADirectoryError(str(root))

        found: list[str] = []

        for path in root.rglob("*"):
            if not path.is_file():
                continue

            if path.name in self.DOCKER_FILENAMES:
                found.append(
                    path.relative_to(root).as_posix()
                )

        return sorted(found)
