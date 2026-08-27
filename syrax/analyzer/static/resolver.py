from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path

from syrax.analyzer.static.symbol import (
    ResolvedCall,
    Symbol,
    SymbolKind,
)


@dataclass
class ModuleIndex:
    """
    Index of symbols belonging to one Python module.
    """

    module: str
    file: Path
    symbols: dict[str, Symbol]


class PythonSymbolResolver:
    """
    Resolve statically discovered Python calls to project symbols.

    Resolution is intentionally conservative.

    Supported resolution strategies:

        1. exact local function
        2. class method through self
        3. imported symbol
        4. module-qualified symbol

    External and dynamically resolved symbols are not falsely
    represented as project symbols.
    """

    def build_index(
        self,
        root: str | Path,
    ) -> dict[str, ModuleIndex]:
        root_path = Path(root).resolve()

        if not root_path.is_dir():
            raise NotADirectoryError(str(root_path))

        indexes: dict[str, ModuleIndex] = {}

        for path in root_path.rglob("*.py"):
            if self._should_ignore(path):
                continue

            module = self._module_name(
                path,
                root_path,
            )

            symbols = self._extract_symbols(
                path,
                module,
            )

            indexes[module] = ModuleIndex(
                module=module,
                file=path,
                symbols=symbols,
            )

        return indexes

    def resolve_file(
        self,
        path: str | Path,
        root: str | Path,
        indexes: dict[str, ModuleIndex] | None = None,
    ) -> list[ResolvedCall]:
        file_path = Path(path).resolve()
        root_path = Path(root).resolve()

        if not file_path.is_file():
            raise FileNotFoundError(str(file_path))

        if indexes is None:
            indexes = self.build_index(root_path)

        module = self._module_name(
            file_path,
            root_path,
        )

        current_index = indexes.get(module)

        if current_index is None:
            return []

        source = file_path.read_text(
            encoding="utf-8",
            errors="strict",
        )

        tree = ast.parse(
            source,
            filename=str(file_path),
        )

        imports = self._extract_imports(tree)

        results: list[ResolvedCall] = []

        self._walk_functions(
            tree=tree,
            module=module,
            file_path=file_path,
            current_index=current_index,
            imports=imports,
            indexes=indexes,
            results=results,
        )

        return results

    def resolve_project(
        self,
        root: str | Path,
    ) -> list[ResolvedCall]:
        root_path = Path(root).resolve()

        indexes = self.build_index(root_path)

        results: list[ResolvedCall] = []

        for index in indexes.values():
            results.extend(
                self.resolve_file(
                    path=index.file,
                    root=root_path,
                    indexes=indexes,
                )
            )

        return results

    def _walk_functions(
        self,
        tree: ast.AST,
        module: str,
        file_path: Path,
        current_index: ModuleIndex,
        imports: dict[str, str],
        indexes: dict[str, ModuleIndex],
        results: list[ResolvedCall],
    ) -> None:
        def visit(
            node: ast.AST,
            scope: str | None,
        ) -> None:
            for child in ast.iter_child_nodes(node):

                if isinstance(
                    child,
                    (
                        ast.FunctionDef,
                        ast.AsyncFunctionDef,
                    ),
                ):
                    qualified_name = (
                        f"{scope}.{child.name}"
                        if scope
                        else child.name
                    )

                    caller = current_index.symbols.get(
                        qualified_name
                    )

                    if caller is not None:
                        for call in self._calls_in_function(
                            child
                        ):
                            callee = self._resolve_call(
                                call=call,
                                caller=caller,
                                imports=imports,
                                current_index=current_index,
                                indexes=indexes,
                            )

                            if callee is not None:
                                results.append(
                                    ResolvedCall(
                                        caller=caller,
                                        callee=callee,
                                        source_file=str(
                                            file_path
                                        ),
                                        source_line=getattr(
                                            call,
                                            "lineno",
                                            1,
                                        ),
                                        source_column=getattr(
                                            call,
                                            "col_offset",
                                            0,
                                        ),
                                        confidence=self._confidence(
                                            call=call,
                                            callee=callee,
                                            caller=caller,
                                            current_index=current_index,
                                            imports=imports,
                                        ),
                                        resolution=self._resolution_type(
                                            call=call,
                                            callee=callee,
                                            caller=caller,
                                            current_index=current_index,
                                            imports=imports,
                                        ),
                                    )
                                )

                    visit(
                        child,
                        qualified_name,
                    )

                elif isinstance(
                    child,
                    ast.ClassDef,
                ):
                    class_scope = (
                        f"{scope}.{child.name}"
                        if scope
                        else child.name
                    )

                    visit(
                        child,
                        class_scope,
                    )

        visit(tree, None)

    def _resolve_call(
        self,
        call: ast.Call,
        caller: Symbol,
        imports: dict[str, str],
        current_index: ModuleIndex,
        indexes: dict[str, ModuleIndex],
    ) -> Symbol | None:
        expression = self._expression_name(
            call.func
        )

        if not expression:
            return None

        # ---------------------------------------------------------
        # Case 1:
        #
        # Same-file function:
        #
        # validate_order()
        #
        # -> validate_order
        # ---------------------------------------------------------

        local = current_index.symbols.get(
            expression
        )

        if local is not None:
            return local

        # ---------------------------------------------------------
        # Case 2:
        #
        # Class method through self:
        #
        # class PaymentService:
        #
        #     def charge(self):
        #         self.validate()
        #
        # self.validate
        #       ↓
        # PaymentService.validate
        # ---------------------------------------------------------

        if expression.startswith("self."):
            class_name = self._class_prefix(
                caller.qualified_name
            )

            if class_name:
                method_name = expression[
                    len("self.") :
                ]

                method = current_index.symbols.get(
                    f"{class_name}.{method_name}"
                )

                if method is not None:
                    return method

        # ---------------------------------------------------------
        # Case 3:
        #
        # Direct class method reference:
        #
        # PaymentService.validate()
        # ---------------------------------------------------------

        class_method = current_index.symbols.get(
            expression
        )

        if class_method is not None:
            return class_method

        # ---------------------------------------------------------
        # Case 4:
        #
        # Imported symbol:
        #
        # from payment.service import charge
        #
        # charge()
        # ---------------------------------------------------------

        imported_target = imports.get(
            expression
        )

        if imported_target:
            return self._find_imported_symbol(
                imported_target,
                indexes,
            )

        # ---------------------------------------------------------
        # Case 5:
        #
        # Module-qualified reference:
        #
        # payment.service.charge()
        # ---------------------------------------------------------

        if "." in expression:
            parts = expression.split(".")

            for index in range(
                len(parts) - 1,
                0,
                -1,
            ):
                module_name = ".".join(
                    parts[:index]
                )

                qualified_name = ".".join(
                    parts[index:]
                )

                module_index = indexes.get(
                    module_name
                )

                if module_index is None:
                    continue

                symbol = module_index.symbols.get(
                    qualified_name
                )

                if symbol is not None:
                    return symbol

        return None

    def _find_imported_symbol(
        self,
        target: str,
        indexes: dict[str, ModuleIndex],
    ) -> Symbol | None:
        parts = target.split(".")

        for index in range(
            len(parts) - 1,
            0,
            -1,
        ):
            module_name = ".".join(
                parts[:index]
            )

            qualified_name = ".".join(
                parts[index:]
            )

            module_index = indexes.get(
                module_name
            )

            if module_index is None:
                continue

            symbol = module_index.symbols.get(
                qualified_name
            )

            if symbol is not None:
                return symbol

        return None

    def _extract_symbols(
        self,
        path: Path,
        module: str,
    ) -> dict[str, Symbol]:
        source = path.read_text(
            encoding="utf-8",
            errors="strict",
        )

        tree = ast.parse(
            source,
            filename=str(path),
        )

        symbols: dict[str, Symbol] = {}

        def visit(
            body: list[ast.stmt],
            parent: str | None,
        ) -> None:
            for node in body:

                if isinstance(
                    node,
                    ast.ClassDef,
                ):
                    qualified_name = (
                        f"{parent}.{node.name}"
                        if parent
                        else node.name
                    )

                    symbols[qualified_name] = Symbol(
                        module=module,
                        qualified_name=qualified_name,
                        name=node.name,
                        kind=SymbolKind.CLASS,
                        file=str(path),
                        line=node.lineno,
                        column=node.col_offset,
                    )

                    visit(
                        node.body,
                        qualified_name,
                    )

                elif isinstance(
                    node,
                    (
                        ast.FunctionDef,
                        ast.AsyncFunctionDef,
                    ),
                ):
                    qualified_name = (
                        f"{parent}.{node.name}"
                        if parent
                        else node.name
                    )

                    kind = (
                        SymbolKind.METHOD
                        if parent
                        else SymbolKind.FUNCTION
                    )

                    symbols[qualified_name] = Symbol(
                        module=module,
                        qualified_name=qualified_name,
                        name=node.name,
                        kind=kind,
                        file=str(path),
                        line=node.lineno,
                        column=node.col_offset,
                    )

                    visit(
                        node.body,
                        qualified_name,
                    )

        visit(tree.body, None)

        return symbols

    @staticmethod
    def _extract_imports(
        tree: ast.AST,
    ) -> dict[str, str]:
        """
        Return:

            local_name -> fully qualified import target
        """

        imports: dict[str, str] = {}

        for node in ast.walk(tree):

            if isinstance(
                node,
                ast.ImportFrom,
            ):
                if not node.module:
                    continue

                prefix = "." * node.level
                prefix += node.module

                for alias in node.names:
                    local_name = (
                        alias.asname
                        or alias.name
                    )

                    imports[local_name] = (
                        f"{prefix}.{alias.name}"
                    )

            elif isinstance(
                node,
                ast.Import,
            ):
                for alias in node.names:
                    local_name = (
                        alias.asname
                        or alias.name.split(".")[0]
                    )

                    imports[local_name] = alias.name

        return imports

    @staticmethod
    def _calls_in_function(
        function: (
            ast.FunctionDef
            | ast.AsyncFunctionDef
        ),
    ) -> list[ast.Call]:
        return [
            node
            for node in ast.walk(function)
            if isinstance(node, ast.Call)
        ]

    @staticmethod
    def _expression_name(
        node: ast.AST,
    ) -> str | None:
        if isinstance(
            node,
            ast.Name,
        ):
            return node.id

        if isinstance(
            node,
            ast.Attribute,
        ):
            parts: list[str] = []

            current: ast.AST | None = node

            while isinstance(
                current,
                ast.Attribute,
            ):
                parts.append(current.attr)
                current = current.value

            if isinstance(
                current,
                ast.Name,
            ):
                parts.append(current.id)

            return ".".join(
                reversed(parts)
            )

        return None

    @staticmethod
    def _module_name(
        path: Path,
        root: Path,
    ) -> str:
        relative = path.relative_to(root)

        parts = list(
            relative.with_suffix("").parts
        )

        if (
            parts
            and parts[-1] == "__init__"
        ):
            parts.pop()

        return ".".join(parts)

    @staticmethod
    def _class_prefix(
        qualified_name: str,
    ) -> str | None:
        """
        Extract the containing class from a method.

        Example:

            PaymentService.charge
                         ↓
            PaymentService
        """

        parts = qualified_name.split(".")

        if len(parts) < 2:
            return None

        return ".".join(parts[:-1])

    @staticmethod
    def _resolution_type(
        call: ast.Call,
        callee: Symbol,
        caller: Symbol,
        current_index: ModuleIndex,
        imports: dict[str, str],
    ) -> str:
        expression = (
            PythonSymbolResolver._expression_name(
                call.func
            )
        )

        if expression is None:
            return "resolved_symbol"

        if expression in current_index.symbols:
            return "exact_local_symbol"

        if expression.startswith("self."):
            return "class_self_method"

        if expression in imports:
            return "imported_symbol"

        if expression in current_index.symbols:
            return "exact_local_symbol"

        if "." in expression:
            return "module_qualified_symbol"

        return "resolved_symbol"

    @staticmethod
    def _confidence(
        call: ast.Call,
        callee: Symbol,
        caller: Symbol,
        current_index: ModuleIndex,
        imports: dict[str, str],
    ) -> float:
        expression = (
            PythonSymbolResolver._expression_name(
                call.func
            )
        )

        if expression is None:
            return 0.90

        if expression.startswith("self."):
            return 0.99

        if expression in current_index.symbols:
            return 0.99

        if expression in imports:
            return 0.97

        if "." in expression:
            return 0.95

        return 0.90

    @staticmethod
    def _should_ignore(
        path: Path,
    ) -> bool:
        ignored = {
            ".venv",
            "venv",
            "node_modules",
            "__pycache__",
            ".git",
            ".pytest_cache",
        }

        return any(
            part in ignored
            for part in path.parts
        )