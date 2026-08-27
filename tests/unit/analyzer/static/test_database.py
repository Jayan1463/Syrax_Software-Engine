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
    """
    Detect database and cache access patterns in Python source.

    The analyzer tracks both:
        import aliases
    and:
        local variables created from database clients.

    Example:

        import redis

        cache = redis.Redis()
        cache.get("key")

    The second access is correctly attributed to Redis.
    """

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

    CACHE_METHODS = {
        "get",
        "set",
        "delete",
        "exists",
        "expire",
        "ttl",
        "hget",
        "hset",
        "hdel",
        "lpush",
        "rpush",
        "lpop",
        "rpop",
        "sadd",
        "srem",
        "smembers",
        "zadd",
        "zrem",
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

        variable_databases = self._find_database_variables(
            tree,
            imported_databases,
        )

        accesses: list[DatabaseAccess] = []

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue

            expression = self._expression_name(node.func)

            database = self._database_from_expression(
                expression=expression,
                imported_databases=imported_databases,
                variable_databases=variable_databases,
            )

            if database is None:
                continue

            operation = self._operation(
                expression=expression,
                database=database,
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
        """
        Map imported names to database technologies.

        Examples:

            import redis
            → {"redis": "Redis"}

            import redis as cache_lib
            → {"cache_lib": "Redis"}

            from psycopg import connect
            → {"connect": "PostgreSQL"}
        """
        result: dict[str, str] = {}

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    database = self.DATABASE_MODULES.get(
                        alias.name
                    )

                    if database:
                        local_name = (
                            alias.asname
                            or alias.name.split(".")[0]
                        )

                        result[local_name] = database

            elif isinstance(node, ast.ImportFrom):
                if not node.module:
                    continue

                database = self.DATABASE_MODULES.get(
                    node.module
                )

                if database:
                    for alias in node.names:
                        local_name = (
                            alias.asname
                            or alias.name
                        )

                        result[local_name] = database

        return result

    def _find_database_variables(
        self,
        tree: ast.AST,
        imported_databases: dict[str, str],
    ) -> dict[str, str]:
        """
        Track variables initialized from database clients.

        Example:

            import redis
            cache = redis.Redis()

        produces:

            {
                "cache": "Redis"
            }
        """
        result: dict[str, str] = {}

        for node in ast.walk(tree):
            if not isinstance(node, ast.Assign):
                continue

            database = self._database_from_constructor(
                node.value,
                imported_databases,
            )

            if database is None:
                continue

            for target in node.targets:
                if isinstance(target, ast.Name):
                    result[target.id] = database

        return result

    def _database_from_constructor(
        self,
        node: ast.AST,
        imported_databases: dict[str, str],
    ) -> str | None:
        """
        Identify database technology from a constructor call.

        Examples:

            redis.Redis()
            sqlite3.connect()
            psycopg.connect()
        """
        if not isinstance(node, ast.Call):
            return None

        expression = self._expression_name(node.func)

        root = expression.split(".", maxsplit=1)[0]

        database = imported_databases.get(root)

        if database:
            return database

        # Direct constructor/function imports.
        database_by_callable = {
            "connect": None,
            "Redis": "Redis",
            "MongoClient": "MongoDB",
            "create_engine": "SQLAlchemy",
        }

        if expression in database_by_callable:
            return database_by_callable[expression]

        return None

    def _database_from_expression(
        self,
        expression: str,
        imported_databases: dict[str, str],
        variable_databases: dict[str, str],
    ) -> str | None:
        root = expression.split(".", maxsplit=1)[0]

        # Example:
        #
        # redis.Redis()
        # redis.Redis.get(...)
        database = imported_databases.get(root)

        if database:
            return database

        # Example:
        #
        # cache.get(...)
        # connection.execute(...)
        #
        # where cache/connection were assigned from a
        # recognized database constructor.
        database = variable_databases.get(root)

        if database:
            return database

        if expression.endswith(
            tuple(
                f".{method}"
                for method in self.SQL_METHODS
            )
        ):
            return "SQL database"

        return None

    def _operation(
        self,
        expression: str,
        database: str,
    ) -> str:
        method = expression.rsplit(".", maxsplit=1)[-1]

        if method in self.SQL_METHODS:
            return "query"

        if (
            database == "Redis"
            and method in self.CACHE_METHODS
        ):
            return "cache"

        if database == "MongoDB":
            if method in {
                "find",
                "find_one",
                "insert_one",
                "insert_many",
                "update_one",
                "update_many",
                "delete_one",
                "delete_many",
            }:
                return "query"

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

        if isinstance(node, ast.Call):
            return DatabaseAnalyzer._expression_name(
                node.func
            )

        return ast.unparse(node)