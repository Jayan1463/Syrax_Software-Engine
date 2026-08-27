from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class SourceLocation:
    """Location of a source-code element."""

    file: str
    line: int
    column: int


@dataclass(frozen=True)
class ImportInfo:
    """An import discovered in source code."""

    module: str
    imported_name: str | None
    alias: str | None
    location: SourceLocation


@dataclass(frozen=True)
class FunctionInfo:
    """A function or method discovered in source code."""

    name: str
    qualified_name: str
    location: SourceLocation
    is_async: bool
    parameters: tuple[str, ...]
    decorators: tuple[str, ...]


@dataclass(frozen=True)
class ClassInfo:
    """A class discovered in source code."""

    name: str
    qualified_name: str
    location: SourceLocation
    bases: tuple[str, ...]
    decorators: tuple[str, ...]


@dataclass
class PythonASTResult:
    """Complete AST extraction result for one Python file."""

    file: str
    imports: list[ImportInfo] = field(default_factory=list)
    functions: list[FunctionInfo] = field(default_factory=list)
    classes: list[ClassInfo] = field(default_factory=list)


class PythonASTAnalyzer:
    """Extract structural information from Python source code."""

    def supports(self, path: Path) -> bool:
        return path.suffix.lower() == ".py"

    def analyze(
        self,
        path: Path,
        relative_to: Path | None = None,
    ) -> PythonASTResult:
        source = path.read_text(
            encoding="utf-8",
            errors="strict",
        )

        tree = ast.parse(
            source,
            filename=str(path),
        )

        file_name = (
            path.relative_to(relative_to).as_posix()
            if relative_to is not None
            else str(path)
        )

        result = PythonASTResult(file=file_name)

        self._extract_imports(tree, file_name, result)
        self._extract_classes_and_functions(
            tree,
            file_name,
            result,
        )

        return result

    def _extract_imports(
        self,
        tree: ast.AST,
        file_name: str,
        result: PythonASTResult,
    ) -> None:
        for node in ast.walk(tree):
            location = self._location(
                file_name,
                node,
            )

            if isinstance(node, ast.Import):
                for alias in node.names:
                    result.imports.append(
                        ImportInfo(
                            module=alias.name,
                            imported_name=None,
                            alias=alias.asname,
                            location=location,
                        )
                    )

            elif isinstance(node, ast.ImportFrom):
                module = "." * node.level

                if node.module:
                    module += node.module

                for alias in node.names:
                    result.imports.append(
                        ImportInfo(
                            module=module,
                            imported_name=alias.name,
                            alias=alias.asname,
                            location=location,
                        )
                    )

    def _extract_classes_and_functions(
        self,
        tree: ast.AST,
        file_name: str,
        result: PythonASTResult,
    ) -> None:
        self._walk_scope(
            body=getattr(tree, "body", []),
            file_name=file_name,
            result=result,
            parent_qualified_name=None,
        )

    def _walk_scope(
        self,
        body: list[ast.stmt],
        file_name: str,
        result: PythonASTResult,
        parent_qualified_name: str | None,
    ) -> None:
        for node in body:
            if isinstance(node, ast.ClassDef):
                qualified_name = self._qualified_name(
                    parent_qualified_name,
                    node.name,
                )

                result.classes.append(
                    ClassInfo(
                        name=node.name,
                        qualified_name=qualified_name,
                        location=self._location(
                            file_name,
                            node,
                        ),
                        bases=tuple(
                            self._expression_name(base)
                            for base in node.bases
                        ),
                        decorators=tuple(
                            self._expression_name(decorator)
                            for decorator in node.decorator_list
                        ),
                    )
                )

                self._walk_scope(
                    body=node.body,
                    file_name=file_name,
                    result=result,
                    parent_qualified_name=qualified_name,
                )

            elif isinstance(
                node,
                (ast.FunctionDef, ast.AsyncFunctionDef),
            ):
                qualified_name = self._qualified_name(
                    parent_qualified_name,
                    node.name,
                )

                parameters = tuple(
                    argument.arg
                    for argument in (
                        list(node.args.posonlyargs)
                        + list(node.args.args)
                        + list(node.args.kwonlyargs)
                    )
                )

                result.functions.append(
                    FunctionInfo(
                        name=node.name,
                        qualified_name=qualified_name,
                        location=self._location(
                            file_name,
                            node,
                        ),
                        is_async=isinstance(
                            node,
                            ast.AsyncFunctionDef,
                        ),
                        parameters=parameters,
                        decorators=tuple(
                            self._expression_name(decorator)
                            for decorator in node.decorator_list
                        ),
                    )
                )

                self._walk_scope(
                    body=node.body,
                    file_name=file_name,
                    result=result,
                    parent_qualified_name=qualified_name,
                )

    @staticmethod
    def _qualified_name(
        parent: str | None,
        name: str,
    ) -> str:
        if parent:
            return f"{parent}.{name}"

        return name

    @staticmethod
    def _location(
        file_name: str,
        node: ast.AST,
    ) -> SourceLocation:
        return SourceLocation(
            file=file_name,
            line=getattr(node, "lineno", 1),
            column=getattr(node, "col_offset", 0),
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

        if isinstance(node, ast.Call):
            return PythonASTAnalyzer._expression_name(node.func)

        return ast.unparse(node)