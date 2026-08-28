from __future__ import annotations

from pathlib import Path
from dataclasses import dataclass, field

from syrax.analyzer.static.python_ast import PythonASTAnalyzer
from syrax.analyzer.static.resolver import PythonSymbolResolver
from syrax.analyzer.static.symbol import (
    ResolvedCall,
    Symbol,
    SymbolKind,
)
from syrax.graph.schema.nodes import GraphNode, NodeKind
from syrax.graph.schema.relationships import (
    GraphRelationship,
    RelationshipKind,
)


@dataclass
class StaticGraph:
    """In-memory representation of the Syrax static graph."""

    nodes: dict[str, GraphNode] = field(default_factory=dict)
    relationships: list[GraphRelationship] = field(
        default_factory=list
    )

    def add_node(self, node: GraphNode) -> None:
        self.nodes.setdefault(node.id, node)

    def add_relationship(
        self,
        relationship: GraphRelationship,
    ) -> None:
        if relationship not in self.relationships:
            self.relationships.append(relationship)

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
    Build a static graph from a Python repository.

    The builder combines:

    - modules
    - files
    - classes
    - functions
    - methods
    - imports
    - calls
    - APIs
    - databases
    """

    def __init__(self) -> None:
        self.ast_analyzer = PythonASTAnalyzer()
        self.symbol_resolver = PythonSymbolResolver()

        # Lazy imports avoid circular imports because the
        # specialized builders depend on StaticGraph.
        from syrax.graph.builder.api import APIGraphBuilder
        from syrax.graph.builder.database import (
            DatabaseGraphBuilder,
        )
        from syrax.graph.builder.configuration import (
            ConfigurationGraphBuilder,
        )
        from syrax.graph.builder.external import (
            ExternalDependencyGraphBuilder,
        )

        self.api_builder = APIGraphBuilder()
        self.database_builder = DatabaseGraphBuilder()
        self.configuration_builder = ConfigurationGraphBuilder()
        self.external_dependency_builder = (
            ExternalDependencyGraphBuilder()
        )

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

        # Add API nodes and EXPOSES relationships.
        self.api_builder.add_to_graph(
            root_path,
            graph,
        )

        # Add database nodes and USES relationships.
        self.database_builder.add_to_graph(
            root_path,
            graph,
        )

        self.configuration_builder.add_to_graph(
            root_path,
            graph,
        )

        self.external_dependency_builder.add_to_graph(
            root_path,
            graph,
        )

        return graph

    def _add_symbols(
        self,
        indexes,
        graph: StaticGraph,
    ) -> None:
        for module_name, index in indexes.items():
            module_node = self._module_node(
                module_name,
                index.file,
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
                symbol_node = self._symbol_to_node(
                    symbol
                )

                graph.add_node(symbol_node)

                graph.add_relationship(
                    GraphRelationship.create(
                        source_id=module_node.id,
                        target_id=symbol_node.id,
                        kind=RelationshipKind.DEFINES,
                        confidence=1.0,
                        source="static_ast",
                        file=symbol.file,
                        line=symbol.line,
                        column=symbol.column,
                    )
                )

                if symbol.kind == SymbolKind.METHOD:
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
                                    target_id=symbol_node.id,
                                    kind=RelationshipKind.CONTAINS,
                                    confidence=1.0,
                                    source="static_ast",
                                    file=symbol.file,
                                    line=symbol.line,
                                    column=symbol.column,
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

            result = self.ast_analyzer.analyze(
                index.file
            )

            for imported in result.imports:
                target_module = (
                    self._resolve_import_module(
                        imported.module,
                        indexes,
                    )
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
                        file=str(index.file),
                        line=imported.location.line,
                        column=imported.location.column,
                        metadata={
                            "imported_name": (
                                imported.imported_name
                                or ""
                            )
                        },
                    )
                )

    def _add_import_relationships(
        self,
        indexes,
        graph: StaticGraph,
    ) -> None:
        for module_name, index in indexes.items():
            result = self.ast_analyzer.analyze(
                index.file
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

                target_symbol = (
                    target_index.symbols.get(
                        imported.imported_name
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
                            "resolution": (
                                "imported_symbol"
                            )
                        },
                    )
                )

    def _add_call_relationships(
        self,
        resolved_calls: list[ResolvedCall],
        graph: StaticGraph,
    ) -> None:
        for call in resolved_calls:
            caller_node = self._symbol_to_node(
                call.caller
            )

            callee_node = self._symbol_to_node(
                call.callee
            )

            graph.add_node(caller_node)
            graph.add_node(callee_node)

            graph.add_relationship(
                GraphRelationship.create(
                    source_id=caller_node.id,
                    target_id=callee_node.id,
                    kind=RelationshipKind.CALLS,
                    confidence=call.confidence,
                    source="static_ast",
                    file=call.source_file,
                    line=call.source_line,
                    column=call.source_column,
                    metadata={
                        "resolution": call.resolution
                    },
                )
            )

    @staticmethod
    def _symbol_to_node(
        symbol: Symbol,
    ) -> GraphNode:
        mapping = {
            SymbolKind.FUNCTION: NodeKind.FUNCTION,
            SymbolKind.METHOD: NodeKind.METHOD,
            SymbolKind.CLASS: NodeKind.CLASS,
            SymbolKind.MODULE: NodeKind.MODULE,
        }

        return GraphNode.create(
            kind=mapping[symbol.kind],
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
