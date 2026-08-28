from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class ExternalDependencyDetection:
    file: str
    line: int
    column: int
    category: str
    service: str
    operation: str
    expression: str
    target: str | None
    confidence: float


class ExternalDependencyAnalyzer:
    """Detect statically identifiable external dependencies."""

    MODULE_SERVICES = {
        "requests": ("http", "HTTP service"),
        "httpx": ("http", "HTTP service"),
        "aiohttp": ("http", "HTTP service"),
        "urllib": ("http", "HTTP service"),
        "redis": ("cache", "Redis"),
        "kafka": ("message_queue", "Kafka"),
        "confluent_kafka": ("message_queue", "Kafka"),
        "pika": ("message_queue", "RabbitMQ"),
        "celery": ("message_queue", "Celery"),
        "kombu": ("message_queue", "Kombu"),
        "boto3": ("cloud", "AWS"),
        "botocore": ("cloud", "AWS"),
        "google.cloud": ("cloud", "Google Cloud"),
        "azure": ("cloud", "Azure"),
        "sqlite3": ("database", "SQLite"),
        "psycopg": ("database", "PostgreSQL"),
        "psycopg2": ("database", "PostgreSQL"),
        "asyncpg": ("database", "PostgreSQL"),
        "mysql": ("database", "MySQL"),
        "pymysql": ("database", "MySQL"),
        "mysql.connector": ("database", "MySQL"),
        "sqlalchemy": ("database", "SQLAlchemy"),
        "pymongo": ("database", "MongoDB"),
    }

    HTTP_METHODS = {
        "get",
        "post",
        "put",
        "patch",
        "delete",
        "head",
        "options",
        "request",
    }

    def analyze(
        self,
        path: str | Path,
        relative_to: str | Path | None = None,
    ) -> list[ExternalDependencyDetection]:
        file_path = Path(path).resolve()

        if not file_path.is_file():
            raise FileNotFoundError(str(file_path))

        source = file_path.read_text(
            encoding="utf-8",
            errors="strict",
        )
        tree = ast.parse(
            source,
            filename=str(file_path),
        )
        file_name = self._display_path(
            file_path,
            relative_to,
        )
        imports = self._imports(tree)

        detections: list[ExternalDependencyDetection] = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue

            expression = self._expression_name(node.func)
            detection = self._detect_call(
                node=node,
                expression=expression,
                imports=imports,
                file_name=file_name,
            )
            if detection is not None:
                detections.append(detection)

        return detections

    def _imports(
        self,
        tree: ast.AST,
    ) -> dict[str, tuple[str, str]]:
        imports: dict[str, tuple[str, str]] = {}

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    service = self._service_for_module(alias.name)
                    if service is None:
                        continue
                    imports[
                        alias.asname
                        or alias.name.split(".")[0]
                    ] = service

            elif isinstance(node, ast.ImportFrom):
                if node.module is None:
                    continue
                service = self._service_for_module(node.module)
                if service is None:
                    continue
                for alias in node.names:
                    imports[alias.asname or alias.name] = service

        return imports

    def _detect_call(
        self,
        *,
        node: ast.Call,
        expression: str,
        imports: dict[str, tuple[str, str]],
        file_name: str,
    ) -> ExternalDependencyDetection | None:
        root = expression.split(".", maxsplit=1)[0]
        imported = imports.get(root)

        if imported is None:
            return self._url_only_detection(
                node,
                expression,
                file_name,
            )

        category, service = imported
        operation = expression.rsplit(".", maxsplit=1)[-1]
        target = self._first_string_argument(node)
        confidence = 0.9

        if category == "http" and operation in self.HTTP_METHODS:
            confidence = 0.97 if self._looks_like_url(target) else 0.9
            service = target or service

        elif category == "cloud" and root == "boto3":
            if target:
                service = f"AWS {target}"
                confidence = 0.95

        elif category == "message_queue":
            confidence = 0.94

        elif category in {
            "database",
            "cache",
        }:
            confidence = 0.95

        return ExternalDependencyDetection(
            file=file_name,
            line=getattr(node, "lineno", 1),
            column=getattr(node, "col_offset", 0),
            category=category,
            service=service,
            operation=operation,
            expression=expression,
            target=target,
            confidence=confidence,
        )

    def _url_only_detection(
        self,
        node: ast.Call,
        expression: str,
        file_name: str,
    ) -> ExternalDependencyDetection | None:
        target = self._first_string_argument(node)
        if not self._looks_like_url(target):
            return None

        return ExternalDependencyDetection(
            file=file_name,
            line=getattr(node, "lineno", 1),
            column=getattr(node, "col_offset", 0),
            category="http",
            service=target or "HTTP service",
            operation=expression.rsplit(".", maxsplit=1)[-1],
            expression=expression,
            target=target,
            confidence=0.82,
        )

    @classmethod
    def _service_for_module(
        cls,
        module: str,
    ) -> tuple[str, str] | None:
        if module in cls.MODULE_SERVICES:
            return cls.MODULE_SERVICES[module]

        parts = module.split(".")
        while len(parts) > 1:
            parts.pop()
            candidate = ".".join(parts)
            if candidate in cls.MODULE_SERVICES:
                return cls.MODULE_SERVICES[candidate]

        return cls.MODULE_SERVICES.get(parts[0])

    @staticmethod
    def _first_string_argument(
        call: ast.Call,
    ) -> str | None:
        if not call.args:
            return None

        first = call.args[0]
        if isinstance(first, ast.Constant) and isinstance(
            first.value,
            str,
        ):
            return first.value

        return None

    @staticmethod
    def _looks_like_url(value: str | None) -> bool:
        return value is not None and value.startswith(
            (
                "http://",
                "https://",
            )
        )

    @staticmethod
    def _expression_name(node: ast.AST) -> str:
        if isinstance(node, ast.Name):
            return node.id

        if isinstance(node, ast.Attribute):
            parts: list[str] = []
            current: ast.AST | None = node

            while isinstance(current, ast.Attribute):
                parts.append(current.attr)
                current = current.value

            if isinstance(current, ast.Name):
                parts.append(current.id)

            return ".".join(reversed(parts))

        return ast.unparse(node)

    @staticmethod
    def _display_path(
        file_path: Path,
        relative_to: str | Path | None,
    ) -> str:
        if relative_to is None:
            return str(file_path)

        root = Path(relative_to).resolve()
        try:
            return file_path.relative_to(root).as_posix()
        except ValueError:
            return str(file_path)
