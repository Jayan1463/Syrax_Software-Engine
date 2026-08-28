from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class SourceLocation:
    """Location of a discovered API declaration."""

    line: int
    column: int


@dataclass(frozen=True)
class APIRoute:
    """A statically discovered HTTP API route."""

    method: str
    path: str
    function: str
    file: str
    line: int
    column: int
    location: SourceLocation


class APIDetector:
    """
    Detect HTTP API routes from Python source code.

    Supported patterns include common decorator-based frameworks:

        @app.get("/users")
        @app.post("/users")

        @router.get("/users")
        @router.post("/users")

        @app.route("/users", methods=["GET"])
        @app.route("/users", methods=["GET", "POST"])

        @router.route("/users", methods=["GET", "POST"])

    The detector is intentionally static. It does not execute
    application code.
    """

    HTTP_METHODS = frozenset(
        {
            "GET",
            "POST",
            "PUT",
            "PATCH",
            "DELETE",
            "OPTIONS",
            "HEAD",
            "TRACE",
        }
    )

    SHORTCUT_METHODS = HTTP_METHODS

    def analyze(
        self,
        path: str | Path,
        relative_to: str | Path | None = None,
    ) -> list[APIRoute]:
        """
        Analyze a Python file and return discovered routes.
        """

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

        routes: list[APIRoute] = []

        for node in ast.walk(tree):
            if not isinstance(
                node,
                (
                    ast.FunctionDef,
                    ast.AsyncFunctionDef,
                ),
            ):
                continue

            routes.extend(
                self._routes_from_function(
                    node=node,
                    file_name=file_name,
                )
            )

        return routes

    def _routes_from_function(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        file_name: str,
    ) -> list[APIRoute]:
        routes: list[APIRoute] = []

        for decorator in node.decorator_list:
            route_definitions = (
                self._parse_decorator(
                    decorator
                )
            )

            for method, route_path in route_definitions:
                routes.append(
                    APIRoute(
                        method=method,
                        path=route_path,
                        function=node.name,
                        file=file_name,
                        line=node.lineno,
                        column=node.col_offset,
                        location=SourceLocation(
                            line=node.lineno,
                            column=node.col_offset,
                        ),
                    )
                )

        return routes

    def _parse_decorator(
        self,
        decorator: ast.expr,
    ) -> list[tuple[str, str]]:
        """
        Parse a route decorator.

        Examples:

            @app.get("/users")

            @router.post("/orders")

            @app.route(
                "/orders",
                methods=["GET", "POST"],
            )
        """

        call: ast.Call | None = None

        if isinstance(decorator, ast.Call):
            call = decorator

        elif isinstance(decorator, ast.Attribute):
            # A decorator without arguments is technically
            # possible, although it is not a normal route
            # declaration.
            return []

        if call is None:
            return []

        decorator_name = self._attribute_name(
            call.func
        )

        if decorator_name is None:
            return []

        method_name = decorator_name.upper()

        # ---------------------------------------------------------
        # Shortcut decorators:
        #
        # @app.get("/users")
        # @router.post("/users")
        # ---------------------------------------------------------

        if method_name in self.SHORTCUT_METHODS:
            route_path = self._first_string_argument(
                call
            )

            if route_path is None:
                return []

            return [
                (
                    method_name,
                    route_path,
                )
            ]

        # ---------------------------------------------------------
        # Generic route decorators:
        #
        # @app.route("/users", methods=["GET", "POST"])
        # ---------------------------------------------------------

        if method_name == "ROUTE":
            route_path = self._first_string_argument(
                call
            )

            if route_path is None:
                return []

            methods = self._methods_keyword(
                call
            )

            if not methods:
                # Flask's default route method is GET.
                methods = ["GET"]

            return [
                (
                    method,
                    route_path,
                )
                for method in methods
            ]

        return []

    @staticmethod
    def _attribute_name(
        node: ast.AST,
    ) -> str | None:
        """
        Return the final attribute name.

        app.get
          -> get

        router.post
          -> post

        app.route
          -> route
        """

        if isinstance(
            node,
            ast.Attribute,
        ):
            return node.attr

        return None

    @staticmethod
    def _first_string_argument(
        call: ast.Call,
    ) -> str | None:
        if not call.args:
            return None

        first = call.args[0]

        if isinstance(
            first,
            ast.Constant,
        ) and isinstance(
            first.value,
            str,
        ):
            return first.value

        return None

    def _methods_keyword(
        self,
        call: ast.Call,
    ) -> list[str]:
        for keyword in call.keywords:
            if keyword.arg != "methods":
                continue

            return self._string_sequence(
                keyword.value
            )

        return []

    def _string_sequence(
        self,
        node: ast.AST,
    ) -> list[str]:
        if isinstance(
            node,
            (ast.List, ast.Tuple, ast.Set),
        ):
            methods: list[str] = []

            for element in node.elts:
                if (
                    isinstance(
                        element,
                        ast.Constant,
                    )
                    and isinstance(
                        element.value,
                        str,
                    )
                ):
                    method = (
                        element.value.upper()
                    )

                    if method in self.HTTP_METHODS:
                        methods.append(method)

            return methods

        return []

    @staticmethod
    def _display_path(
        file_path: Path,
        relative_to: str | Path | None,
    ) -> str:
        if relative_to is None:
            return str(file_path)

        root = Path(
            relative_to
        ).resolve()

        try:
            return file_path.relative_to(
                root
            ).as_posix()
        except ValueError:
            return str(file_path)