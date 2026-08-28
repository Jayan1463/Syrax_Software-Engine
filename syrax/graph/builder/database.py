from __future__ import annotations

from pathlib import Path

from syrax.analyzer.static.database import (
    DatabaseAnalyzer,
)
from syrax.graph.builder.static import StaticGraph
from syrax.graph.schema.nodes import (
    GraphNode,
    NodeKind,
)
from syrax.graph.schema.relationships import (
    GraphRelationship,
    RelationshipKind,
)


class DatabaseGraphBuilder:
    """
    Convert statically detected database accesses into
    first-class graph nodes.
    """

    def __init__(self) -> None:
        self.analyzer = DatabaseAnalyzer()

    def add_to_graph(
        self,
        root: str | Path,
        graph: StaticGraph,
    ) -> None:
        root_path = Path(root).resolve()

        for path in root_path.rglob("*.py"):
            if self._should_ignore(path):
                continue

            self._process_file(
                path,
                root_path,
                graph,
            )

    def _process_file(
        self,
        path: Path,
        root: Path,
        graph: StaticGraph,
    ) -> None:
        try:
            accesses = self.analyzer.analyze(
                path,
                relative_to=root,
            )
        except (
            SyntaxError,
            UnicodeDecodeError,
        ):
            return

        if not accesses:
            return

        module_name = self._module_name(
            path,
            root,
        )

        module_node = GraphNode.create(
            kind=NodeKind.MODULE,
            name=module_name.split(".")[-1],
            qualified_name=module_name,
            file=str(path),
        )

        graph.add_node(module_node)

        database_nodes: dict[
            str,
            GraphNode,
        ] = {}

        for access in accesses:
            database_node = database_nodes.get(
                access.database
            )

            if database_node is None:
                database_node = GraphNode.create(
                    kind=NodeKind.DATABASE,
                    name=access.database,
                    qualified_name=(
                        f"database:{access.database}"
                    ),
                )

                database_nodes[
                    access.database
                ] = database_node

                graph.add_node(
                    database_node
                )

            graph.add_relationship(
                GraphRelationship.create(
                    source_id=module_node.id,
                    target_id=database_node.id,
                    kind=RelationshipKind.USES,
                    confidence=1.0,
                    source="static_ast",
                    file=str(path),
                    line=access.line,
                    metadata={
                        "operation": access.operation,
                        "expression": access.expression,
                    },
                )
            )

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