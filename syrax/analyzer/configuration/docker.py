from __future__ import annotations

from pathlib import Path


class DockerConfigurationAnalyzer:
    """Discover Docker and Compose configuration files."""

    DOCKER_FILENAMES = {
        "Dockerfile",
        "docker-compose.yml",
        "docker-compose.yaml",
        "compose.yml",
        "compose.yaml",
    }

    def analyze(self, repository: str | Path) -> list[str]:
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