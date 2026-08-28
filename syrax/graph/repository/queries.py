from __future__ import annotations

from typing import Any, Iterable

from syrax.graph.repository.neo4j import Neo4jGraphRepository
from syrax.graph.schema.relationships import RelationshipKind


class Neo4jGraphQueries:
    """Reusable parameterized queries for the persisted Syrax graph."""

    _DEPENDENCY_TYPES = (
        RelationshipKind.DEPENDS_ON,
        RelationshipKind.IMPORTS,
        RelationshipKind.CALLS,
        RelationshipKind.USES,
        RelationshipKind.CONNECTS_TO,
        RelationshipKind.EXPOSES,
    )

    def __init__(
        self,
        repository: Neo4jGraphRepository,
    ) -> None:
        self.repository = repository

    def direct_dependencies(
        self,
        node_id: str,
    ) -> list[dict[str, Any]]:
        return self._related_nodes(
            """
            MATCH (source:SyraxNode {id: $node_id})-[relationship]->(target:SyraxNode)
            WHERE type(relationship) IN $relationship_types
            RETURN target AS node, relationship AS relationship
            ORDER BY target.id
            """,
            node_id,
            self._DEPENDENCY_TYPES,
        )

    def reverse_dependencies(
        self,
        node_id: str,
    ) -> list[dict[str, Any]]:
        return self._related_nodes(
            """
            MATCH (source:SyraxNode)-[relationship]->(target:SyraxNode {id: $node_id})
            WHERE type(relationship) IN $relationship_types
            RETURN source AS node, relationship AS relationship
            ORDER BY source.id
            """,
            node_id,
            self._DEPENDENCY_TYPES,
        )

    def callers(
        self,
        node_id: str,
    ) -> list[dict[str, Any]]:
        return self._related_nodes(
            """
            MATCH (source:SyraxNode)-[relationship:CALLS]->(target:SyraxNode {id: $node_id})
            RETURN source AS node, relationship AS relationship
            ORDER BY source.id
            """,
            node_id,
        )

    def callees(
        self,
        node_id: str,
    ) -> list[dict[str, Any]]:
        return self._related_nodes(
            """
            MATCH (source:SyraxNode {id: $node_id})-[relationship:CALLS]->(target:SyraxNode)
            RETURN target AS node, relationship AS relationship
            ORDER BY target.id
            """,
            node_id,
        )

    def upstream_dependencies(
        self,
        node_id: str,
        max_depth: int = 5,
    ) -> list[dict[str, Any]]:
        depth = self._validated_depth(max_depth)
        return self._path_query(
            f"""
            MATCH path = (source:SyraxNode)-[*1..{depth}]->(target:SyraxNode {{id: $node_id}})
            WHERE all(relationship IN relationships(path) WHERE type(relationship) IN $relationship_types)
            RETURN path
            ORDER BY length(path), source.id
            """,
            node_id=node_id,
            relationship_types=self._type_names(
                self._DEPENDENCY_TYPES
            ),
        )

    def downstream_dependencies(
        self,
        node_id: str,
        max_depth: int = 5,
    ) -> list[dict[str, Any]]:
        depth = self._validated_depth(max_depth)
        return self._path_query(
            f"""
            MATCH path = (source:SyraxNode {{id: $node_id}})-[*1..{depth}]->(target:SyraxNode)
            WHERE all(relationship IN relationships(path) WHERE type(relationship) IN $relationship_types)
            RETURN path
            ORDER BY length(path), target.id
            """,
            node_id=node_id,
            relationship_types=self._type_names(
                self._DEPENDENCY_TYPES
            ),
        )

    def api_dependencies(
        self,
        node_id: str | None = None,
    ) -> list[dict[str, Any]]:
        if node_id is None:
            query = """
            MATCH (source:SyraxNode)-[relationship:EXPOSES]->(target:SyraxNode:API)
            RETURN source AS source, target AS target, relationship AS relationship
            ORDER BY source.id, target.id
            """
            return self._records(query)

        query = """
        MATCH (source:SyraxNode {id: $node_id})-[relationship:EXPOSES]->(target:SyraxNode:API)
        RETURN source AS source, target AS target, relationship AS relationship
        ORDER BY target.id
        """
        return self._records(
            query,
            node_id=node_id,
        )

    def database_consumers(
        self,
        database_id: str,
    ) -> list[dict[str, Any]]:
        query = """
        MATCH (source:SyraxNode)-[relationship:USES]->(target:SyraxNode:Database {id: $database_id})
        RETURN source AS node, relationship AS relationship
        ORDER BY source.id
        """
        return self._records(
            query,
            database_id=database_id,
        )

    def shortest_dependency_paths(
        self,
        source_id: str,
        target_id: str,
        max_depth: int = 8,
    ) -> list[dict[str, Any]]:
        depth = self._validated_depth(max_depth)
        return self._path_query(
            f"""
            MATCH path = shortestPath(
                (source:SyraxNode {{id: $source_id}})-[*1..{depth}]-(target:SyraxNode {{id: $target_id}})
            )
            WHERE all(relationship IN relationships(path) WHERE type(relationship) IN $relationship_types)
            RETURN path
            """,
            source_id=source_id,
            target_id=target_id,
            relationship_types=self._type_names(
                self._DEPENDENCY_TYPES
            ),
        )

    def dependency_paths_between(
        self,
        source_id: str,
        target_id: str,
        max_depth: int = 5,
    ) -> list[dict[str, Any]]:
        depth = self._validated_depth(max_depth)
        return self._path_query(
            f"""
            MATCH path = (source:SyraxNode {{id: $source_id}})-[*1..{depth}]->(target:SyraxNode {{id: $target_id}})
            WHERE all(relationship IN relationships(path) WHERE type(relationship) IN $relationship_types)
            RETURN path
            ORDER BY length(path)
            """,
            source_id=source_id,
            target_id=target_id,
            relationship_types=self._type_names(
                self._DEPENDENCY_TYPES
            ),
        )

    def blast_radius(
        self,
        node_id: str,
        max_depth: int = 5,
    ) -> list[dict[str, Any]]:
        return self.downstream_dependencies(
            node_id,
            max_depth=max_depth,
        )

    def graph_neighborhood(
        self,
        node_id: str,
        max_depth: int = 2,
    ) -> list[dict[str, Any]]:
        depth = self._validated_depth(max_depth)
        return self._path_query(
            f"""
            MATCH path = (center:SyraxNode {{id: $node_id}})-[*1..{depth}]-(neighbor:SyraxNode)
            RETURN path
            ORDER BY length(path), neighbor.id
            """,
            node_id=node_id,
        )

    def critical_nodes(
        self,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        if limit < 1:
            raise ValueError(
                "limit must be greater than zero"
            )

        query = """
        MATCH (node:SyraxNode)
        OPTIONAL MATCH (node)-[outgoing]->(:SyraxNode)
        WITH node, count(outgoing) AS outgoing_count
        OPTIONAL MATCH (:SyraxNode)-[incoming]->(node)
        WITH node, outgoing_count, count(incoming) AS incoming_count
        RETURN
            node AS node,
            outgoing_count AS outgoing_count,
            incoming_count AS incoming_count,
            outgoing_count + incoming_count AS score
        ORDER BY score DESC, node.id
        LIMIT $limit
        """
        return self._records(
            query,
            limit=limit,
        )

    def relationship_provenance(
        self,
        source_id: str,
        target_id: str | None = None,
        kind: RelationshipKind | None = None,
    ) -> list[dict[str, Any]]:
        query = """
        MATCH (source:SyraxNode {id: $source_id})-[relationship]->(target:SyraxNode)
        WHERE ($target_id IS NULL OR target.id = $target_id)
          AND ($kind IS NULL OR type(relationship) = $kind)
        RETURN
            source.id AS source_id,
            target.id AS target_id,
            type(relationship) AS type,
            relationship.source AS source,
            relationship.confidence AS confidence,
            relationship.file AS file,
            relationship.line AS line,
            relationship.column AS column,
            relationship.metadata AS metadata
        ORDER BY target.id, type
        """
        return self._records(
            query,
            source_id=source_id,
            target_id=target_id,
            kind=(
                self._type_name(kind)
                if kind is not None
                else None
            ),
        )

    def _related_nodes(
        self,
        query: str,
        node_id: str,
        relationship_types: Iterable[RelationshipKind] | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "node_id": node_id,
        }
        if relationship_types is not None:
            params["relationship_types"] = self._type_names(
                relationship_types
            )
        return self._records(
            query,
            **params,
        )

    def _path_query(
        self,
        query: str,
        **params: Any,
    ) -> list[dict[str, Any]]:
        return self._records(
            query,
            **params,
        )

    def _records(
        self,
        query: str,
        **params: Any,
    ) -> list[dict[str, Any]]:
        def read(tx: Any) -> list[dict[str, Any]]:
            result = tx.run(
                query,
                **params,
            )
            return [
                self._record_data(record)
                for record in result
            ]

        return self.repository.execute_read(read)

    @staticmethod
    def _record_data(record: Any) -> dict[str, Any]:
        if hasattr(
            record,
            "data",
        ):
            return record.data()

        return dict(record)

    @classmethod
    def _type_names(
        cls,
        kinds: Iterable[RelationshipKind],
    ) -> list[str]:
        return [
            cls._type_name(kind)
            for kind in kinds
        ]

    @staticmethod
    def _type_name(
        kind: RelationshipKind,
    ) -> str:
        return kind.name

    @staticmethod
    def _validated_depth(
        max_depth: int,
    ) -> int:
        if not 1 <= max_depth <= 32:
            raise ValueError(
                "max_depth must be between 1 and 32"
            )

        return max_depth
