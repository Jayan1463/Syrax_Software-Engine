from __future__ import annotations

from pathlib import Path

from syrax.analyzer.configuration.config import (
    ConfigurationAnalyzer,
)


def test_configuration_analyzer_detects_infrastructure_and_manifests(
    tmp_path: Path,
) -> None:
    (tmp_path / "service.py").write_text(
        """
import os

dsn = os.getenv("DATABASE_URL")
secret = os.environ["API_TOKEN"]
""",
        encoding="utf-8",
    )
    (tmp_path / "Dockerfile").write_text(
        """
FROM python:3.12-slim
ENV PORT=8000
EXPOSE 8000
VOLUME /data
""",
        encoding="utf-8",
    )
    (tmp_path / "docker-compose.yml").write_text(
        """
services:
  api:
    image: syrax-api:latest
    ports:
      - "8000:8000"
    volumes:
      - "./data:/data"
    networks:
      - syrax
    environment:
      - DATABASE_URL=postgres://db/syrax
      - API_TOKEN
networks:
  syrax:
""",
        encoding="utf-8",
    )
    (tmp_path / "pyproject.toml").write_text(
        """
[project]
requires-python = ">=3.12"
dependencies = ["neo4j>=5"]
""",
        encoding="utf-8",
    )

    analysis = ConfigurationAnalyzer().analyze(tmp_path)

    files = {
        item.path: item.format
        for item in analysis.files
    }
    assert files["Dockerfile"] == "docker"
    assert files["docker-compose.yml"] == "yaml"
    assert files["pyproject.toml"] == "toml"

    env_names = {
        item.name
        for item in analysis.environment_variables
    }
    assert env_names == {
        "API_TOKEN",
        "DATABASE_URL",
    }

    services = {
        service.name: service
        for service in analysis.services
    }
    assert services["dockerfile"].runtime == "python:3.12-slim"
    assert "8000" in services["dockerfile"].ports
    assert services["api"].image == "syrax-api:latest"
    assert "8000:8000" in services["api"].ports
    assert "DATABASE_URL" in services["api"].environment

    manifest = analysis.manifests[0]
    assert manifest.ecosystem == "python"
    assert manifest.dependencies == ("neo4j>=5",)
    assert manifest.runtime_versions == ("python>=3.12",)
