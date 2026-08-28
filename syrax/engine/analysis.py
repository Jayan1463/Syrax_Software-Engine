from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from syrax.analyzer.configuration.config import (
    ConfigurationAnalyzer,
)
from syrax.analyzer.configuration.docker import (
    DockerConfigurationAnalyzer,
)
from syrax.analyzer.configuration.env import (
    EnvironmentAnalyzer,
)
from syrax.analyzer.dependency.extractor import (
    DependencyExtractor,
)
from syrax.analyzer.repository.detector import (
    TechnologyDetector,
)
from syrax.analyzer.repository.manifest import (
    ManifestReader,
)
from syrax.analyzer.repository.scanner import (
    RepositoryScanner,
)


class RepositoryAnalysisService:
    """Orchestrates repository-level analysis."""

    def __init__(self) -> None:
        self.scanner = RepositoryScanner()
        self.technology_detector = TechnologyDetector()
        self.manifest_reader = ManifestReader()
        self.dependency_extractor = DependencyExtractor()
        self.environment_analyzer = EnvironmentAnalyzer()
        self.docker_analyzer = DockerConfigurationAnalyzer()
        self.configuration_analyzer = ConfigurationAnalyzer()

    def analyze(
        self,
        repository: str | Path,
    ) -> dict[str, Any]:
        scan = self.scanner.scan(repository)

        technologies = self.technology_detector.detect(scan)

        manifests = self.manifest_reader.read(scan.root)

        dependencies = self.dependency_extractor.extract(
            scan.root
        )

        environment = self.environment_analyzer.analyze(
            scan.root
        )

        docker = self.docker_analyzer.analyze(
            scan.root
        )

        configurations = self.configuration_analyzer.analyze(
            scan.root
        )

        return {
            "repository": str(scan.root),
            "file_count": scan.file_count,
            "extensions": scan.extensions,
            "technologies": [
                asdict(item)
                for item in technologies
            ],
            "manifests": [
                {
                    "filename": item.filename,
                    "type": item.manifest_type,
                }
                for item in manifests
            ],
            "dependencies": [
                asdict(item)
                for item in dependencies
            ],
            "environment_variables": environment,
            "docker_services": [
                asdict(item)
                for item in docker
            ],
            "configuration_files": [
                asdict(item)
                for item in configurations.files
            ],
            "configuration_services": [
                asdict(item)
                for item in configurations.services
            ],
            "configuration_manifests": [
                asdict(item)
                for item in configurations.manifests
            ],
        }
