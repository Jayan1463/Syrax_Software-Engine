from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class APIRoute:
    """An HTTP API route discovered in source."""

    file: str
    function: str
    path: str
    method: str
    line: int
    framework: str


class APIRouteAnalyzer:
    """Detect HTTP routes from common Python web frameworks."""

    FASTAPI_METHODS = {
        "get",
        "post",
        "put",
        "patch",
        "delete",
        "options",
        "head",
        "trace",
    }

    FLASK_METHODS = {
        "route",
    }

    def analyze(
        self,
        path: str | Path,
        relative_to: str | Path | None = None,
    ) -> list[APIRoute]:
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

        routes: list[APIRoute] = []

        for node in ast.walk(tree):
            if not isinstance(
                node,
                (ast.FunctionDef, ast.AsyncFunctionDef),
            ):
                continue

            for decorator in node.decorator_list:
                route = self._parse_decorator(
                    decorator,
                    node,
                    file_name,
                )

                if route is not None:
                    routes.append(route)

        return routes

    def _parse_decorator(
        self,
        decorator: ast.expr,
        function: ast.FunctionDef | ast.AsyncFunctionDef,
        file_name: str,
    ) -> APIRoute | None:
        if not isinstance(decorator, ast.Call):
            return None

        if not isinstance(
            decorator.func,
            ast.Attribute,
        ):
            return None

        method_name = decorator.func.attr.lower()

        if method_name in self.FASTAPI_METHODS:
            if not decorator.args:
                return None

            path = self._string_value(
                decorator.args[0]
            )

            if path is None:
                return None

            return APIRoute(
                file=file_name,
                function=function.name,
                path=path,
                method=method_name.upper(),
                line=function.lineno,
                framework="fastapi",
            )

        if method_name in self.FLASK_METHODS:
            if not decorator.args:
                return None

            path = self._string_value(
                decorator.args[0]
            )

            if path is None:
                return None

            method = self._flask_method(decorator)

            return APIRoute(
                file=file_name,
                function=function.name,
                path=path,
                method=method,
                line=function.lineno,
                framework="flask",
            )

        return None

    @staticmethod
    def _flask_method(
        decorator: ast.Call,
    ) -> str:
        for keyword in decorator.keywords:
            if keyword.arg != "methods":
                continue

            if isinstance(keyword.value, (ast.List, ast.Tuple)):
                values = [
                    APIRouteAnalyzer._string_value(item)
                    for item in keyword.value.elts
                ]

                values = [
                    value.upper()
                    for value in values
                    if value is not None
                ]

                if values:
                    return ",".join(values)

        return "GET"

    @staticmethod
    def _string_value(
        node: ast.expr,
    ) -> str | None:
        if isinstance(node, ast.Constant) and isinstance(
            node.value,
            str,
        ):
            return node.value

        return None