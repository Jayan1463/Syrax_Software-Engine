from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from syrax.config.settings import Neo4jSettings
from syrax.graph.builder.static import StaticGraph
from syrax.graph.repository import (
    Neo4jGraphQueries,
    Neo4jGraphRepository,
)
from syrax.graph.schema.nodes import GraphNode, NodeKind
from syrax.graph.schema.relationships import (
    GraphRelationship,
    RelationshipKind,
)


@dataclass
class RecordedQuery:
    query: str
    params: dict[str, Any]


class FakeResult:
    def __init__(
        self,
        records: list[dict[str, Any]] | None = None,
    ) -> None:
        self.records = records or []
        self.consumed = False

    def __iter__(self):
        return iter(self.records)

    def consume(self) -> None:
        self.consumed = True


@dataclass
class FakeTransaction:
    queries: list[RecordedQuery]
    result_records: list[dict[str, Any]] = field(
        default_factory=list
    )

    def run(
        self,
        query: str,
        **params: Any,
    ) -> FakeResult:
        self.queries.append(
            RecordedQuery(
                query=query,
                params=params,
            )
        )
        return FakeResult(self.result_records)


class FakeSession:
    def __init__(
        self,
        driver: "FakeDriver",
        database: str,
    ) -> None:
        self.driver = driver
        self.database = database

    def __enter__(self) -> "FakeSession":
        self.driver.session_databases.append(
            self.database
        )
        return self

    def __exit__(
        self,
        exc_type: object,
        exc: object,
        traceback: object,
    ) -> None:
        return None

    def execute_write(self, work):
        self.driver.write_count += 1
        tx = FakeTransaction(
            self.driver.queries
        )
        return work(tx)

    def execute_read(self, work):
        self.driver.read_count += 1
        tx = FakeTransaction(
            self.driver.queries,
            self.driver.result_records,
        )
        return work(tx)


@dataclass
class FakeDriver:
    queries: list[RecordedQuery] = field(
        default_factory=list
    )
    session_databases: list[str] = field(
        default_factory=list
    )
    result_records: list[dict[str, Any]] = field(
        default_factory=list
    )
    read_count: int = 0
    write_count: int = 0
    closed: bool = False
    verified: bool = False

    def session(
        self,
        **kwargs: Any,
    ) -> FakeSession:
        return FakeSession(
            self,
            kwargs["database"],
        )

    def verify_connectivity(self) -> None:
        self.verified = True

    def close(self) -> None:
        self.closed = True


def make_repository(
    driver: FakeDriver,
) -> Neo4jGraphRepository:
    settings = Neo4jSettings(
        uri="bolt://graph.example:7687",
        username="neo4j",
        password="secret",
        database="syrax",
        max_transaction_retry_time=3.0,
    )

    def factory(
        uri: str,
        **kwargs: Any,
    ) -> FakeDriver:
        assert uri == settings.uri
        assert kwargs["auth"] == (
            settings.username,
            settings.password,
        )
        assert kwargs["max_transaction_retry_time"] == 3.0
        return driver

    return Neo4jGraphRepository(
        settings=settings,
        driver_factory=factory,
    )


def test_persist_static_graph_merges_nodes_and_relationships() -> None:
    driver = FakeDriver()
    repository = make_repository(driver)
    graph = StaticGraph()

    module = GraphNode.create(
        kind=NodeKind.MODULE,
        name="orders",
        qualified_name="orders",
        file="/repo/orders.py",
        metadata={
            "language": "python",
        },
    )
    api = GraphNode.create(
        kind=NodeKind.API,
        name="GET /orders",
        qualified_name="orders:GET /orders",
        file="/repo/orders.py",
        line=10,
        column=0,
        metadata={
            "method": "GET",
            "path": "/orders",
        },
    )
    relationship = GraphRelationship.create(
        source_id=module.id,
        target_id=api.id,
        kind=RelationshipKind.EXPOSES,
        confidence=0.99,
        source="static_ast",
        file="/repo/orders.py",
        line=10,
        column=0,
        metadata={
            "resolution": "route_decorator",
        },
    )

    graph.add_node(module)
    graph.add_node(api)
    graph.add_relationship(relationship)

    repository.persist_static_graph(graph)

    assert driver.write_count == 1
    assert driver.session_databases == [
        "syrax",
    ]
    assert len(driver.queries) == 3

    module_query = driver.queries[0]
    assert "MERGE (node:SyraxNode:Module {id: $id})" in module_query.query
    assert module_query.params["id"] == module.id
    assert module_query.params["properties"]["metadata"] == {
        "language": "python",
    }

    relationship_query = driver.queries[-1]
    assert "MERGE (source)-[rel:EXPOSES {identity: $identity}]->(target)" in relationship_query.query
    assert relationship_query.params["source_id"] == module.id
    assert relationship_query.params["target_id"] == api.id
    assert relationship_query.params["properties"]["kind"] == "exposes"
    assert relationship_query.params["properties"]["confidence"] == 0.99
    assert relationship_query.params["properties"]["metadata"] == {
        "resolution": "route_decorator",
    }


def test_schema_initialization_uses_declared_statements() -> None:
    driver = FakeDriver()
    repository = make_repository(driver)

    repository.initialize_schema()

    assert driver.write_count == len(
        Neo4jGraphRepository.schema_statements()
    )
    assert [
        query.query
        for query in driver.queries
    ] == Neo4jGraphRepository.schema_statements()


def test_connection_verification_and_shutdown() -> None:
    driver = FakeDriver()
    repository = make_repository(driver)

    repository.verify_connection()
    repository.close()

    assert driver.verified is True
    assert driver.closed is True


def test_queries_are_parameterized() -> None:
    driver = FakeDriver(
        result_records=[
            {
                "node": {
                    "id": "module:payments",
                }
            }
        ]
    )
    repository = make_repository(driver)
    queries = Neo4jGraphQueries(repository)

    result = queries.direct_dependencies(
        "module:orders"
    )

    assert result == driver.result_records
    recorded = driver.queries[0]
    assert "$node_id" in recorded.query
    assert "module:orders" not in recorded.query
    assert recorded.params["node_id"] == "module:orders"
    assert recorded.params["relationship_types"] == [
        "DEPENDS_ON",
        "IMPORTS",
        "CALLS",
        "USES",
        "CONNECTS_TO",
        "EXPOSES",
    ]


def test_depth_limited_queries_validate_dynamic_pattern_bounds() -> None:
    driver = FakeDriver()
    repository = make_repository(driver)
    queries = Neo4jGraphQueries(repository)

    paths = queries.downstream_dependencies(
        "module:orders",
        max_depth=3,
    )

    assert paths == []
    assert "[*1..3]" in driver.queries[0].query

    try:
        queries.downstream_dependencies(
            "module:orders",
            max_depth=0,
        )
    except ValueError as exc:
        assert "max_depth" in str(exc)
    else:
        raise AssertionError(
            "invalid traversal depth was accepted"
        )
