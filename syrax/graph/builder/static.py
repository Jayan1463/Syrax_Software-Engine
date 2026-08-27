

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from syrax.graph.builder.api import APIGraphBuilder
from syrax.graph.builder.database import DatabaseGraphBuilder

from syrax.analyzer.static.python_ast import (
    PythonASTAnalyzer,
)
from syrax.analyzer.static.resolver import (
    PythonSymbolResolver,
)
from syrax.analyzer.static.symbol import (
    ResolvedCall,
    Symbol,
    SymbolKind,
)
from syrax.graph.schema.nodes import (
    GraphNode,
    NodeKind,
)
from syrax.graph.schema.relationships import (
    GraphRelationship,
    RelationshipKind,
)


@dataclass
class StaticGraph:
    """
    In-memory representation of Syrax's static system graph.
    """

    nodes: dict[str, GraphNode] = field(default_factory=dict)
    relationships: list[GraphRelationship] = field(
        default_factory=list
    )

    def add_node(self, node: GraphNode) -> None:
        """
        Add a node.

        If the same node already exists, its existing definition
        is preserved.
        """
        self.nodes.setdefault(node.id, node)

    def add_relationship(
        self,
        relationship: GraphRelationship,
    ) -> None:
        """
        Add a relationship if an identical relationship does not
        already exist.
        """
        if relationship not in self.relationships:
            self.relationships.append(
                relationship
            )

    def get_node(
        self,
        node_id: str,
    ) -> GraphNode | None:
        return self.nodes.get(node_id)

    def relationships_from(
        self,
        node_id: str,
    ) -> list[GraphRelationship]:
        return [
            relationship
            for relationship in self.relationships
            if relationship.source_id == node_id
        ]

    def relationships_to(
        self,
        node_id: str,
    ) -> list[GraphRelationship]:
        return [
            relationship
            for relationship in self.relationships
            if relationship.target_id == node_id
        ]

    def relationships_of_kind(
        self,
        kind: RelationshipKind,
    ) -> list[GraphRelationship]:
        return [
            relationship
            for relationship in self.relationships
            if relationship.kind == kind
        ]

    @property
    def node_count(self) -> int:
        return len(self.nodes)

    @property
    def relationship_count(self) -> int:
        return len(self.relationships)


class StaticGraphBuilder:
    """
    Build a static program graph from a Python repository.

    The builder combines:
        - AST symbols
        - imports
        - resolved calls

    into one graph.
    """

    def __init__(self) -> None:
        self.ast_analyzer = PythonASTAnalyzer()
        self.symbol_resolver = PythonSymbolResolver()

    def build(
        self,
        root: str | Path,
    ) -> StaticGraph:
        root_path = Path(root).resolve()

        if not root_path.is_dir():
            raise NotADirectoryError(
                str(root_path)
            )

        graph = StaticGraph()

        indexes = self.symbol_resolver.build_index(
            root_path
        )

        self._add_symbols(
            indexes,
            graph,
        )

        self._add_module_relationships(
            indexes,
            graph,
        )

        resolved_calls = (
            self.symbol_resolver.resolve_project(
                root_path
            )
        )

        self._add_call_relationships(
            resolved_calls,
            graph,
        )

        self._add_import_relationships(
            indexes,
            graph,
        )

        return graph

    def _add_symbols(
        self,
        indexes,
        graph: StaticGraph,
    ) -> None:
        for module_name, index in indexes.items():
            module_node = GraphNode.create(
                kind=NodeKind.MODULE,
                name=module_name.split(".")[-1],
                qualified_name=module_name,
                file=str(index.file),
            )

            graph.add_node(module_node)

            file_node = GraphNode.create(
                kind=NodeKind.FILE,
                name=index.file.name,
                qualified_name=str(index.file),
                file=str(index.file),
            )

            graph.add_node(file_node)

            graph.add_relationship(
                GraphRelationship.create(
                    source_id=module_node.id,
                    target_id=file_node.id,
                    kind=RelationshipKind.CONTAINS,
                    confidence=1.0,
                    source="static_ast",
                    file=str(index.file),
                )
            )

            for symbol in index.symbols.values():
                node = self._symbol_to_node(
                    symbol
                )

                graph.add_node(node)

                graph.add_relationship(
                    GraphRelationship.create(
                        source_id=module_node.id,
                        target_id=node.id,
                        kind=RelationshipKind.DEFINES,
                        confidence=1.0,
                        source="static_ast",
                        file=symbol.file,
                        line=symbol.line,
                        column=symbol.column,
                    )
                )

                if symbol.kind in {
                    SymbolKind.METHOD,
                }:
                    parent_name = (
                        self._parent_symbol_name(
                            symbol.qualified_name
                        )
                    )

                    if parent_name:
                        parent = index.symbols.get(
                            parent_name
                        )

                        if parent:
                            parent_node = (
                                self._symbol_to_node(
                                    parent
                                )
                            )

                            graph.add_node(
                                parent_node
                            )

                            graph.add_relationship(
                                GraphRelationship.create(
                                    source_id=parent_node.id,
                                    target_id=node.id,
                                    kind=RelationshipKind.CONTAINS,
                                    confidence=1.0,
                                    source="static_ast",
                                    file=symbol.file,
                                    line=symbol.line,
                                )
                            )

    def _add_module_relationships(
        self,
        indexes,
        graph: StaticGraph,
    ) -> None:
        for module_name, index in indexes.items():
            source_module = self._module_node(
                module_name,
                index.file,
            )

            graph.add_node(source_module)

            source_file = index.file

            result = self.ast_analyzer.analyze(
                source_file,
            )

            for imported in result.imports:
                target_module = self._resolve_import_module(
                    imported.module,
                    indexes,
                )

                if target_module is None:
                    continue

                target_index = indexes.get(
                    target_module
                )

                if target_index is None:
                    continue

                target_node = self._module_node(
                    target_module,
                    target_index.file,
                )

                graph.add_node(target_node)

                graph.add_relationship(
                    GraphRelationship.create(
                        source_id=source_module.id,
                        target_id=target_node.id,
                        kind=RelationshipKind.IMPORTS,
                        confidence=1.0,
                        source="static_ast",
                        file=str(source_file),
                        line=imported.location.line,
                        column=imported.location.column,
                        metadata={
                            "imported_name": (
                                imported.imported_name
                                or ""
                            ),
                        },
                    )
                )

    def _add_import_relationships(
        self,
        indexes,
        graph: StaticGraph,
    ) -> None:
        """
        Add imported-symbol dependency relationships.

        This supplements module-level IMPORTS relationships
        with a more precise DEPENDS_ON edge when a concrete
        project symbol is imported.
        """
        for module_name, index in indexes.items():
            result = self.ast_analyzer.analyze(
                index.file,
            )

            source_module = self._module_node(
                module_name,
                index.file,
            )

            for imported in result.imports:
                if not imported.imported_name:
                    continue

                target_module_name = (
                    self._resolve_import_module(
                        imported.module,
                        indexes,
                    )
                )

                if target_module_name is None:
                    continue

                target_index = indexes.get(
                    target_module_name
                )

                if target_index is None:
                    continue

                target_symbol_name = (
                    imported.imported_name
                )

                target_symbol = (
                    target_index.symbols.get(
                        target_symbol_name
                    )
                )

                if target_symbol is None:
                    continue

                target_node = self._symbol_to_node(
                    target_symbol
                )

                graph.add_relationship(
                    GraphRelationship.create(
                        source_id=source_module.id,
                        target_id=target_node.id,
                        kind=RelationshipKind.DEPENDS_ON,
                        confidence=0.97,
                        source="static_ast",
                        file=str(index.file),
                        line=imported.location.line,
                        column=imported.location.column,
                        metadata={
                            "resolution": "imported_symbol",
                        },
                    )
                )

    def _add_call_relationships(
        self,
        resolved_calls: list[ResolvedCall],
        graph: StaticGraph,
    ) -> None:
        for call in resolved_calls:
            caller = self._symbol_to_node(
                call.caller
            )

            callee = self._symbol_to_node(
                call.callee
            )

            graph.add_node(caller)
            graph.add_node(callee)

            graph.add_relationship(
                GraphRelationship.create(
                    source_id=caller.id,
                    target_id=callee.id,
                    kind=RelationshipKind.CALLS,
                    confidence=call.confidence,
                    source="static_ast",
                    file=call.source_file,
                    line=call.source_line,
                    column=call.source_column,
                    metadata={
                        "resolution": call.resolution,
                    },
                )
            )

    @staticmethod
    def _symbol_to_node(
        symbol: Symbol,
    ) -> GraphNode:
        kind_mapping = {
            SymbolKind.FUNCTION: NodeKind.FUNCTION,
            SymbolKind.METHOD: NodeKind.METHOD,
            SymbolKind.CLASS: NodeKind.CLASS,
            SymbolKind.MODULE: NodeKind.MODULE,
        }

        return GraphNode.create(
            kind=kind_mapping[symbol.kind],
            name=symbol.name,
            qualified_name=symbol.qualified_name,
            file=symbol.file,
            line=symbol.line,
            column=symbol.column,
        )

    @staticmethod
    def _module_node(
        module_name: str,
        file: Path,
    ) -> GraphNode:
        return GraphNode.create(
            kind=NodeKind.MODULE,
            name=module_name.split(".")[-1],
            qualified_name=module_name,
            file=str(file),
        )

    @staticmethod
    def _parent_symbol_name(
        qualified_name: str,
    ) -> str | None:
        parts = qualified_name.split(".")

        if len(parts) < 2:
            return None

        return ".".join(parts[:-1])

    @staticmethod
    def _resolve_import_module(
        imported_module: str,
        indexes,
    ) -> str | None:
        """
        Resolve an import to a module existing inside the
        analyzed repository.

        We intentionally avoid claiming that external packages
        belong to the project graph.
        """
        if imported_module in indexes:
            return imported_module

        candidates = [
            module
            for module in indexes
            if module.startswith(
                f"{imported_module}."
            )
        ]

        if candidates:
            return sorted(
                candidates,
                key=len,
            )[0]

        return None