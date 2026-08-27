from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DatabaseAccess:
    """Database-related operation discovered in source."""

    file: str
    database: str
    operation: str
    expression: str
    line: int


class DatabaseAnalyzer:
    """Detect common Python database access patterns."""

    DATABASE_MODULES = {
        "sqlite3": "SQLite",
        "psycopg": "PostgreSQL",
        "psycopg2": "PostgreSQL",
        "asyncpg": "PostgreSQL",
        "mysql": "MySQL",
        "pymysql": "MySQL",
        "mysql.connector": "MySQL",
        "sqlalchemy": "SQLAlchemy",
        "redis": "Redis",
        "pymongo": "MongoDB",
    }

    SQL_METHODS = {
        "execute",
        "executemany",
        "executescript",
    }

    def analyze(
        self,
        path: str | Path,
        relative_to: str | Path | None = None,
    ) -> list[DatabaseAccess]:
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

        file_name = (
            file_path.relative_to(
                Path(relative_to).resolve()
            ).as_posix()
            if relative_to is not None
            else str(file_path)
        )

        imported_databases = self._find_database_imports(tree)

        accesses: list[DatabaseAccess] = []

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue

            expression = self._expression_name(node.func)

            database = self._database_from_expression(
                expression,
                imported_databases,
            )

            if database is None:
                continue

            operation = self._operation(
                expression
            )

            accesses.append(
                DatabaseAccess(
                    file=file_name,
                    database=database,
                    operation=operation,
                    expression=expression,
                    line=getattr(node, "lineno", 1),
                )
            )

        return accesses

    def _find_database_imports(
        self,
        tree: ast.AST,
    ) -> dict[str, str]:
        result: dict[str, str] = {}

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    database = self.DATABASE_MODULES.get(
                        alias.name
                    )

                    if database:
                        result[
                            alias.asname or alias.name.split(".")[0]
                        ] = database

            elif isinstance(node, ast.ImportFrom):
                if not node.module:
                    continue

                database = self.DATABASE_MODULES.get(
                    node.module
                )

                if database:
                    for alias in node.names:
                        result[
                            alias.asname or alias.name
                        ] = database

        return result

    def _database_from_expression(
        self,
        expression: str,
        imported_databases: dict[str, str],
    ) -> str | None:
        root = expression.split(".", maxsplit=1)[0]

        if root in imported_databases:
            return imported_databases[root]

        if expression.endswith(
            tuple(
                f".{method}"
                for method in self.SQL_METHODS
            )
        ):
            return "SQL database"

        return None

    def _operation(self, expression: str) -> str:
        method = expression.rsplit(".", maxsplit=1)[-1]

        if method in self.SQL_METHODS:
            return "query"

        if method in {
            "get",
            "set",
            "delete",
            "hget",
            "hset",
            "lpush",
            "rpush",
            "sadd",
        }:
            return "cache"

        return "database_access"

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