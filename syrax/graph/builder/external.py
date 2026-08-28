from __future__ import annotations

from pathlib import Path

from syrax.analyzer.dependency.external import (
    ExternalDependencyAnalyzer,
    ExternalDependencyDetection,
)
from syrax.graph.builder.static import StaticGraph
from syrax.graph.schema.nodes import GraphNode, NodeKind
from syrax.graph.schema.relationships import (
    GraphRelationship,
    RelationshipKind,
)


class ExternalDependencyGraphBuilder:
    """Add statically detected external dependencies to StaticGraph."""

    def __init__(self) -> None:
        self.analyzer = ExternalDependencyAnalyzer()

    def add_to_graph(
        self,
        root: str | Path,
        graph: StaticGraph,
    ) -> None:
        root_path = Path(root).resolve()

        for path in root_path.rglob("*.py"):
            if self._should_ignore(path):
                continue

            try:
                detections = self.analyzer.analyze(
                    path,
                    relative_to=root_path,
                )
            except (
                SyntaxError,
                UnicodeDecodeError,
            ):
                continue

            if not detections:
                continue

            module_name = self._module_name(
                path,
                root_path,
            )
            module_node = GraphNode.create(
                kind=NodeKind.MODULE,
                name=module_name.split(".")[-1],
                qualified_name=module_name,
                file=str(path),
            )
            graph.add_node(module_node)

            for detection in detections:
                self._add_detection(
                    graph,
                    module_node,
                    detection,
                )

    @staticmethod
    def _add_detection(
        graph: StaticGraph,
        module_node: GraphNode,
        detection: ExternalDependencyDetection,
    ) -> None:
        service_node = GraphNode.create(
            kind=NodeKind.EXTERNAL_SERVICE,
            name=detection.service,
            qualified_name=(
                f"{detection.category}:{detection.service}"
            ),
            metadata={
                "category": detection.category,
                "target": detection.target or "",
            },
        )
        graph.add_node(service_node)
        graph.add_relationship(
            GraphRelationship.create(
                source_id=module_node.id,
                target_id=service_node.id,
                kind=RelationshipKind.CONNECTS_TO,
                confidence=detection.confidence,
                source="static_external_dependency",
                file=detection.file,
                line=detection.line,
                column=detection.column,
                metadata={
                    "category": detection.category,
                    "operation": detection.operation,
                    "expression": detection.expression,
                    "target": detection.target or "",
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
        if parts and parts[-1] == "__init__":
            parts.pop()
        return ".".join(parts)

    @staticmethod
    def _should_ignore(
        path: Path,
    ) -> bool:
        return any(
            part
            in {
                ".venv",
                "venv",
                "node_modules",
                "__pycache__",
                ".git",
                ".pytest_cache",
            }
            for part in path.parts
        )
