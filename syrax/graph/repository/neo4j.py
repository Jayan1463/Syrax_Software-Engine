from __future__ import annotations

import json
from dataclasses import dataclass
from hashlib import sha256
from typing import Any, Callable, Protocol

from syrax.config.settings import Neo4jSettings, load_settings
from syrax.graph.builder.static import StaticGraph
from syrax.graph.schema.nodes import GraphNode, NodeKind
from syrax.graph.schema.relationships import (
    GraphRelationship,
    RelationshipKind,
)


class Neo4jRepositoryError(RuntimeError):
    """Raised when Neo4j persistence or query execution fails."""


class Neo4jDependencyError(Neo4jRepositoryError):
    """Raised when the official Neo4j Python driver is unavailable."""


class Neo4jDriver(Protocol):
    def session(self, **kwargs: Any) -> Any:
        ...

    def close(self) -> None:
        ...


DriverFactory = Callable[..., Neo4jDriver]


@dataclass(frozen=True, slots=True)
class _SerializedRelationship:
    identity: str
    source_id: str
    target_id: str
    type_name: str
    properties: dict[str, Any]


class Neo4jGraphRepository:
    """
    Persist and query Syrax graphs through the official Neo4j driver.

    The driver factory is injectable so tests can verify transaction and
    Cypher behavior without requiring a live Neo4j server.
    """

    _NODE_LABELS: dict[NodeKind, str] = {
        NodeKind.PROJECT: "Project",
        NodeKind.MODULE: "Module",
        NodeKind.FILE: "File",
        NodeKind.CLASS: "Class",
        NodeKind.FUNCTION: "Function",
        NodeKind.METHOD: "Method",
        NodeKind.API: "API",
        NodeKind.DATABASE: "Database",
        NodeKind.EXTERNAL_SERVICE: "ExternalService",
        NodeKind.CONFIGURATION: "Configuration",
        NodeKind.ENVIRONMENT_VARIABLE: "EnvironmentVariable",
        NodeKind.SERVICE: "Service",
    }

    _RELATIONSHIP_TYPES: dict[RelationshipKind, str] = {
        kind: kind.name
        for kind in RelationshipKind
    }

    def __init__(
        self,
        settings: Neo4jSettings | None = None,
        driver_factory: DriverFactory | None = None,
    ) -> None:
        self.settings = settings or load_settings().neo4j
        factory = driver_factory or self._load_driver_factory()
        self._driver = factory(
            self.settings.uri,
            auth=(
                self.settings.username,
                self.settings.password,
            ),
            max_transaction_retry_time=(
                self.settings.max_transaction_retry_time
            ),
        )

    def close(self) -> None:
        self._driver.close()

    def __enter__(self) -> "Neo4jGraphRepository":
        return self

    def __exit__(
        self,
        exc_type: object,
        exc: object,
        traceback: object,
    ) -> None:
        self.close()

    def verify_connection(self) -> None:
        try:
            verifier = getattr(
                self._driver,
                "verify_connectivity",
                None,
            )
            if verifier is not None:
                verifier()
                return

            self.execute_read(
                lambda tx: list(
                    tx.run(
                        "RETURN 1 AS ok"
                    )
                )
            )
        except Exception as exc:
            raise Neo4jRepositoryError(
                "Neo4j connection verification failed"
            ) from exc

    def initialize_schema(self) -> None:
        for statement in self.schema_statements():
            self.execute_write(
                lambda tx, query=statement: tx.run(
                    query
                ).consume()
            )

    def persist_static_graph(
        self,
        graph: StaticGraph,
    ) -> None:
        def persist(tx: Any) -> None:
            for node in graph.nodes.values():
                self._merge_node(
                    tx,
                    node,
                )

            for relationship in graph.relationships:
                self._merge_relationship(
                    tx,
                    relationship,
                )

        self.execute_write(persist)

    def execute_read(
        self,
        work: Callable[[Any], Any],
    ) -> Any:
        return self._execute_transaction(
            "read",
            work,
        )

    def execute_write(
        self,
        work: Callable[[Any], Any],
    ) -> Any:
        return self._execute_transaction(
            "write",
            work,
        )

    @classmethod
    def schema_statements(cls) -> list[str]:
        return [
            (
                "CREATE CONSTRAINT syrax_node_id IF NOT EXISTS "
                "FOR (n:SyraxNode) REQUIRE n.id IS UNIQUE"
            ),
            (
                "CREATE INDEX syrax_node_kind IF NOT EXISTS "
                "FOR (n:SyraxNode) ON (n.kind)"
            ),
            (
                "CREATE INDEX syrax_node_qualified_name IF NOT EXISTS "
                "FOR (n:SyraxNode) ON (n.qualified_name)"
            ),
            (
                "CREATE INDEX syrax_relationship_identity IF NOT EXISTS "
                "FOR ()-[r]-() ON (r.identity)"
            ),
            (
                "CREATE INDEX syrax_relationship_kind IF NOT EXISTS "
                "FOR ()-[r]-() ON (r.kind)"
            ),
            (
                "CREATE INDEX syrax_relationship_source IF NOT EXISTS "
                "FOR ()-[r]-() ON (r.source)"
            ),
        ]

    @classmethod
    def _node_properties(
        cls,
        node: GraphNode,
    ) -> dict[str, Any]:
        return {
            "id": node.id,
            "kind": node.kind.value,
            "name": node.name,
            "qualified_name": node.qualified_name,
            "file": node.file,
            "line": node.line,
            "column": node.column,
            "metadata": node.metadata_dict,
            "metadata_json": cls._stable_json(
                node.metadata_dict
            ),
        }

    @classmethod
    def _relationship_properties(
        cls,
        relationship: GraphRelationship,
    ) -> _SerializedRelationship:
        metadata = relationship.metadata_dict
        payload = {
            "source_id": relationship.source_id,
            "target_id": relationship.target_id,
            "kind": relationship.kind.value,
            "confidence": relationship.confidence,
            "source": relationship.source,
            "file": relationship.file,
            "line": relationship.line,
            "column": relationship.column,
            "metadata": metadata,
        }
        identity = sha256(
            cls._stable_json(payload).encode(
                "utf-8"
            )
        ).hexdigest()

        return _SerializedRelationship(
            identity=identity,
            source_id=relationship.source_id,
            target_id=relationship.target_id,
            type_name=cls._relationship_type(
                relationship.kind
            ),
            properties={
                "identity": identity,
                "kind": relationship.kind.value,
                "confidence": relationship.confidence,
                "source": relationship.source,
                "file": relationship.file,
                "line": relationship.line,
                "column": relationship.column,
                "metadata": metadata,
                "metadata_json": cls._stable_json(
                    metadata
                ),
            },
        )

    @classmethod
    def _node_label(
        cls,
        kind: NodeKind,
    ) -> str:
        return cls._NODE_LABELS[kind]

    @classmethod
    def _relationship_type(
        cls,
        kind: RelationshipKind,
    ) -> str:
        return cls._RELATIONSHIP_TYPES[kind]

    @staticmethod
    def _stable_json(value: dict[str, Any]) -> str:
        return json.dumps(
            value,
            sort_keys=True,
            separators=(
                ",",
                ":",
            ),
        )

    @staticmethod
    def _load_driver_factory() -> DriverFactory:
        try:
            from neo4j import GraphDatabase
        except ImportError as exc:
            raise Neo4jDependencyError(
                "Install the official Neo4j Python driver "
                "to use graph persistence."
            ) from exc

        return GraphDatabase.driver

    def _merge_node(
        self,
        tx: Any,
        node: GraphNode,
    ) -> None:
        label = self._node_label(node.kind)
        tx.run(
            (
                f"MERGE (node:SyraxNode:{label} {{id: $id}}) "
                "SET node += $properties"
            ),
            id=node.id,
            properties=self._node_properties(node),
        ).consume()

    def _merge_relationship(
        self,
        tx: Any,
        relationship: GraphRelationship,
    ) -> None:
        serialized = self._relationship_properties(
            relationship
        )
        tx.run(
            (
                "MATCH (source:SyraxNode {id: $source_id}) "
                "MATCH (target:SyraxNode {id: $target_id}) "
                f"MERGE (source)-[rel:{serialized.type_name} "
                "{identity: $identity}]->(target) "
                "SET rel += $properties"
            ),
            source_id=serialized.source_id,
            target_id=serialized.target_id,
            identity=serialized.identity,
            properties=serialized.properties,
        ).consume()

    def _execute_transaction(
        self,
        mode: str,
        work: Callable[[Any], Any],
    ) -> Any:
        try:
            with self._driver.session(
                database=self.settings.database
            ) as session:
                if mode == "read":
                    executor = getattr(
                        session,
                        "execute_read",
                        None,
                    ) or session.read_transaction
                    return executor(work)

                executor = getattr(
                    session,
                    "execute_write",
                    None,
                ) or session.write_transaction
                return executor(work)
        except Exception as exc:
            raise Neo4jRepositoryError(
                f"Neo4j {mode} transaction failed"
            ) from exc
