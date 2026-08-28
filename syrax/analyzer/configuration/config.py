from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any


IGNORED_DIRECTORIES = {
    ".git",
    ".pytest_cache",
    ".venv",
    "__pycache__",
    "node_modules",
    "venv",
}


@dataclass(frozen=True, slots=True)
class ConfigurationFile:
    path: str
    format: str
    line: int
    confidence: float


@dataclass(frozen=True, slots=True)
class EnvironmentVariableReference:
    name: str
    file: str
    line: int
    column: int
    expression: str
    confidence: float


@dataclass(frozen=True, slots=True)
class ServiceConfiguration:
    name: str
    file: str
    line: int
    source: str
    image: str | None = None
    build: str | None = None
    runtime: str | None = None
    ports: tuple[str, ...] = ()
    volumes: tuple[str, ...] = ()
    networks: tuple[str, ...] = ()
    environment: tuple[str, ...] = ()
    confidence: float = 1.0


@dataclass(frozen=True, slots=True)
class DependencyManifest:
    path: str
    format: str
    ecosystem: str
    dependencies: tuple[str, ...]
    runtime_versions: tuple[str, ...]
    confidence: float


@dataclass(frozen=True, slots=True)
class ConfigurationAnalysis:
    files: tuple[ConfigurationFile, ...]
    environment_variables: tuple[
        EnvironmentVariableReference,
        ...
    ]
    services: tuple[ServiceConfiguration, ...]
    manifests: tuple[DependencyManifest, ...]


class ConfigurationAnalyzer:
    """Discover repository configuration and infrastructure facts."""

    EXTENSIONS = {
        ".yaml": "yaml",
        ".yml": "yaml",
        ".json": "json",
        ".toml": "toml",
        ".ini": "ini",
        ".cfg": "ini",
        ".conf": "config",
    }

    NAMES = {
        ".env": "dotenv",
        "Makefile": "make",
        "Dockerfile": "docker",
    }

    MANIFEST_NAMES = {
        "pyproject.toml",
        "requirements.txt",
        "package.json",
        "package-lock.json",
        "poetry.lock",
    }

    ENV_REFERENCE_PATTERNS = (
        re.compile(
            r"os\.getenv\(\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']"
        ),
        re.compile(
            r"os\.environ(?:\.get)?\(\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']"
        ),
        re.compile(
            r"os\.environ\[\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']\s*\]"
        ),
        re.compile(
            r"process\.env\.([A-Za-z_][A-Za-z0-9_]*)"
        ),
        re.compile(
            r"process\.env\[\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']\s*\]"
        ),
    )

    def analyze(
        self,
        repository: str | Path,
    ) -> ConfigurationAnalysis:
        root = Path(repository).expanduser().resolve()

        if not root.is_dir():
            raise NotADirectoryError(str(root))

        files: list[ConfigurationFile] = []
        environment_variables: list[
            EnvironmentVariableReference
        ] = []
        services: list[ServiceConfiguration] = []
        manifests: list[DependencyManifest] = []

        for path in root.rglob("*"):
            if self._ignored(path):
                continue

            if not path.is_file():
                continue

            relative_path = path.relative_to(root).as_posix()
            fmt = self._configuration_format(path)

            if fmt is not None:
                files.append(
                    ConfigurationFile(
                        path=relative_path,
                        format=fmt,
                        line=1,
                        confidence=1.0,
                    )
                )

            environment_variables.extend(
                self._environment_references(
                    path,
                    root,
                )
            )

            if path.name in self.MANIFEST_NAMES:
                manifest = self._manifest(
                    path,
                    root,
                )
                if manifest is not None:
                    manifests.append(manifest)

            if path.name == "Dockerfile":
                services.append(
                    self._dockerfile_service(
                        path,
                        root,
                    )
                )

            if path.name in {
                "docker-compose.yml",
                "docker-compose.yaml",
                "compose.yml",
                "compose.yaml",
            }:
                services.extend(
                    self._compose_services(
                        path,
                        root,
                    )
                )

        return ConfigurationAnalysis(
            files=tuple(
                sorted(
                    files,
                    key=lambda item: item.path,
                )
            ),
            environment_variables=tuple(
                sorted(
                    environment_variables,
                    key=lambda item: (
                        item.file,
                        item.line,
                        item.name,
                    ),
                )
            ),
            services=tuple(
                sorted(
                    services,
                    key=lambda item: (
                        item.file,
                        item.name,
                    ),
                )
            ),
            manifests=tuple(
                sorted(
                    manifests,
                    key=lambda item: item.path,
                )
            ),
        )

    def discover_files(
        self,
        repository: str | Path,
    ) -> list[ConfigurationFile]:
        return list(
            self.analyze(repository).files
        )

    @classmethod
    def _configuration_format(
        cls,
        path: Path,
    ) -> str | None:
        fmt = cls.NAMES.get(path.name)

        if fmt is None:
            fmt = cls.EXTENSIONS.get(
                path.suffix.lower()
            )

        return fmt

    @staticmethod
    def _ignored(path: Path) -> bool:
        return any(
            part in IGNORED_DIRECTORIES
            for part in path.parts
        )

    def _environment_references(
        self,
        path: Path,
        root: Path,
    ) -> list[EnvironmentVariableReference]:
        if path.suffix.lower() not in {
            ".py",
            ".js",
            ".jsx",
            ".ts",
            ".tsx",
        }:
            return []

        try:
            lines = path.read_text(
                encoding="utf-8",
                errors="strict",
            ).splitlines()
        except (OSError, UnicodeDecodeError):
            return []

        references: list[
            EnvironmentVariableReference
        ] = []
        relative_path = path.relative_to(root).as_posix()

        for line_number, line in enumerate(
            lines,
            start=1,
        ):
            for pattern in self.ENV_REFERENCE_PATTERNS:
                for match in pattern.finditer(line):
                    references.append(
                        EnvironmentVariableReference(
                            name=match.group(1),
                            file=relative_path,
                            line=line_number,
                            column=match.start(1),
                            expression=match.group(0),
                            confidence=0.99,
                        )
                    )

        return references

    def _manifest(
        self,
        path: Path,
        root: Path,
    ) -> DependencyManifest | None:
        relative_path = path.relative_to(root).as_posix()

        try:
            if path.name == "pyproject.toml":
                return self._pyproject_manifest(
                    path,
                    relative_path,
                )

            if path.name == "requirements.txt":
                return self._requirements_manifest(
                    path,
                    relative_path,
                )

            if path.name == "package.json":
                return self._package_manifest(
                    path,
                    relative_path,
                )

            if path.name == "package-lock.json":
                return self._package_lock_manifest(
                    path,
                    relative_path,
                )

            if path.name == "poetry.lock":
                return self._poetry_lock_manifest(
                    path,
                    relative_path,
                )
        except (OSError, UnicodeDecodeError, ValueError, tomllib.TOMLDecodeError):
            return None

        return None

    @staticmethod
    def _pyproject_manifest(
        path: Path,
        relative_path: str,
    ) -> DependencyManifest:
        data = tomllib.loads(
            path.read_text(encoding="utf-8")
        )
        project = data.get("project", {})
        dependencies = list(
            project.get("dependencies", [])
        )
        optional = project.get(
            "optional-dependencies",
            {},
        )
        if isinstance(optional, dict):
            for values in optional.values():
                if isinstance(values, list):
                    dependencies.extend(values)

        runtime_versions: list[str] = []
        requires_python = project.get(
            "requires-python"
        )
        if isinstance(requires_python, str):
            runtime_versions.append(
                f"python{requires_python}"
            )

        return DependencyManifest(
            path=relative_path,
            format="toml",
            ecosystem="python",
            dependencies=tuple(
                sorted(str(item) for item in dependencies)
            ),
            runtime_versions=tuple(runtime_versions),
            confidence=1.0,
        )

    @staticmethod
    def _requirements_manifest(
        path: Path,
        relative_path: str,
    ) -> DependencyManifest:
        dependencies = []
        for line in path.read_text(
            encoding="utf-8"
        ).splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            dependencies.append(stripped)

        return DependencyManifest(
            path=relative_path,
            format="requirements",
            ecosystem="python",
            dependencies=tuple(sorted(dependencies)),
            runtime_versions=(),
            confidence=1.0,
        )

    @staticmethod
    def _package_manifest(
        path: Path,
        relative_path: str,
    ) -> DependencyManifest:
        data = json.loads(
            path.read_text(encoding="utf-8")
        )
        dependencies: list[str] = []
        for section in (
            "dependencies",
            "devDependencies",
            "peerDependencies",
            "optionalDependencies",
        ):
            values = data.get(section, {})
            if isinstance(values, dict):
                dependencies.extend(values.keys())

        runtime_versions = []
        engines = data.get("engines", {})
        if isinstance(engines, dict):
            runtime_versions.extend(
                f"{key}{value}"
                for key, value in sorted(
                    engines.items()
                )
            )

        return DependencyManifest(
            path=relative_path,
            format="json",
            ecosystem="node",
            dependencies=tuple(sorted(set(dependencies))),
            runtime_versions=tuple(runtime_versions),
            confidence=1.0,
        )

    @staticmethod
    def _package_lock_manifest(
        path: Path,
        relative_path: str,
    ) -> DependencyManifest:
        data = json.loads(
            path.read_text(encoding="utf-8")
        )
        packages = data.get("packages", {})
        dependencies = []
        if isinstance(packages, dict):
            dependencies = [
                name.removeprefix("node_modules/")
                for name in packages
                if name.startswith("node_modules/")
            ]

        return DependencyManifest(
            path=relative_path,
            format="json-lock",
            ecosystem="node",
            dependencies=tuple(sorted(dependencies)),
            runtime_versions=(),
            confidence=1.0,
        )

    @staticmethod
    def _poetry_lock_manifest(
        path: Path,
        relative_path: str,
    ) -> DependencyManifest:
        content = path.read_text(encoding="utf-8")
        dependencies = re.findall(
            r"(?m)^name\s*=\s*\"([^\"]+)\"",
            content,
        )

        return DependencyManifest(
            path=relative_path,
            format="poetry-lock",
            ecosystem="python",
            dependencies=tuple(sorted(dependencies)),
            runtime_versions=(),
            confidence=0.99,
        )

    def _dockerfile_service(
        self,
        path: Path,
        root: Path,
    ) -> ServiceConfiguration:
        relative_path = path.relative_to(root).as_posix()
        content = path.read_text(
            encoding="utf-8",
            errors="ignore",
        ).splitlines()

        runtime = None
        ports: list[str] = []
        volumes: list[str] = []
        environment: list[str] = []

        for line in content:
            stripped = line.strip()
            if stripped.upper().startswith("FROM "):
                runtime = stripped.split()[1]
            elif stripped.upper().startswith("EXPOSE "):
                ports.extend(stripped.split()[1:])
            elif stripped.upper().startswith("VOLUME "):
                volumes.append(
                    stripped.partition(" ")[2].strip()
                )
            elif stripped.upper().startswith("ENV "):
                variable = stripped.split()[1].split(
                    "=",
                    maxsplit=1,
                )[0]
                environment.append(variable)

        return ServiceConfiguration(
            name=path.parent.name
            if path.parent != root
            else "dockerfile",
            file=relative_path,
            line=1,
            source="dockerfile",
            runtime=runtime,
            ports=tuple(sorted(set(ports))),
            volumes=tuple(sorted(set(volumes))),
            environment=tuple(sorted(set(environment))),
            confidence=1.0,
        )

    def _compose_services(
        self,
        path: Path,
        root: Path,
    ) -> list[ServiceConfiguration]:
        relative_path = path.relative_to(root).as_posix()
        lines = path.read_text(
            encoding="utf-8",
            errors="ignore",
        ).splitlines()
        service_ranges = self._compose_service_ranges(lines)

        return [
            ServiceConfiguration(
                name=name,
                file=relative_path,
                line=start,
                source="docker-compose",
                image=self._compose_scalar(
                    block,
                    "image",
                ),
                build=self._compose_scalar(
                    block,
                    "build",
                ),
                ports=tuple(
                    self._compose_list_values(
                        block,
                        "ports",
                    )
                ),
                volumes=tuple(
                    self._compose_list_values(
                        block,
                        "volumes",
                    )
                ),
                networks=tuple(
                    self._compose_list_values(
                        block,
                        "networks",
                    )
                ),
                environment=tuple(
                    self._compose_environment_values(block)
                ),
                confidence=0.95,
            )
            for name, start, block in service_ranges
        ]

    @staticmethod
    def _compose_service_ranges(
        lines: list[str],
    ) -> list[tuple[str, int, list[str]]]:
        in_services = False
        current: tuple[str, int, list[str]] | None = None
        services: list[tuple[str, int, list[str]]] = []

        for line_number, line in enumerate(
            lines,
            start=1,
        ):
            if re.match(r"^services:\s*$", line):
                in_services = True
                continue

            if not in_services:
                continue

            if re.match(r"^[A-Za-z0-9_-]+:\s*$", line):
                break

            match = re.match(
                r"^  ([A-Za-z0-9_.-]+):\s*$",
                line,
            )

            if match:
                if current is not None:
                    services.append(current)
                current = (
                    match.group(1),
                    line_number,
                    [],
                )
                continue

            if current is not None:
                current[2].append(line)

        if current is not None:
            services.append(current)

        return services

    @staticmethod
    def _compose_scalar(
        block: list[str],
        key: str,
    ) -> str | None:
        pattern = re.compile(
            rf"^\s+{re.escape(key)}:\s*(.+?)\s*$"
        )
        for line in block:
            match = pattern.match(line)
            if match:
                return match.group(1).strip("\"'")

        return None

    @staticmethod
    def _compose_list_values(
        block: list[str],
        key: str,
    ) -> list[str]:
        values: list[str] = []
        in_section = False
        section_indent = 0

        for line in block:
            section = re.match(
                rf"^(\s+){re.escape(key)}:\s*(.*)$",
                line,
            )
            if section:
                in_section = True
                section_indent = len(section.group(1))
                inline = section.group(2).strip()
                if inline.startswith("[") and inline.endswith("]"):
                    values.extend(
                        item.strip().strip("\"'")
                        for item in inline[1:-1].split(",")
                        if item.strip()
                    )
                continue

            if in_section:
                indent = len(line) - len(line.lstrip(" "))
                if line.strip() and indent <= section_indent:
                    break

                match = re.match(r"^\s+-\s*(.+?)\s*$", line)
                if match:
                    values.append(
                        match.group(1).strip("\"'")
                    )

        return sorted(set(values))

    @staticmethod
    def _compose_environment_values(
        block: list[str],
    ) -> list[str]:
        values: list[str] = []
        raw = ConfigurationAnalyzer._compose_list_values(
            block,
            "environment",
        )
        values.extend(
            item.split("=", maxsplit=1)[0]
            for item in raw
        )

        for line in block:
            match = re.match(
                r"^\s+([A-Za-z_][A-Za-z0-9_]*):\s*.*$",
                line,
            )
            if match and values:
                values.append(match.group(1))

        return sorted(set(values))
