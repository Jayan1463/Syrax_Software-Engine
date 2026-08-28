from __future__ import annotations

from pathlib import Path

from syrax.analyzer.dependency.external import (
    ExternalDependencyAnalyzer,
)
from syrax.graph.builder.static import StaticGraphBuilder
from syrax.graph.schema.nodes import NodeKind
from syrax.graph.schema.relationships import RelationshipKind


def test_external_dependency_analyzer_detects_clients(
    tmp_path: Path,
) -> None:
    source = tmp_path / "service.py"
    source.write_text(
        """
import requests
import redis
from kafka import KafkaProducer
import boto3

requests.get("https://payments.example/health")
cache = redis.Redis()
producer = KafkaProducer()
s3 = boto3.client("s3")
""",
        encoding="utf-8",
    )

    detections = ExternalDependencyAnalyzer().analyze(
        source,
        relative_to=tmp_path,
    )

    by_category = {
        detection.category
        for detection in detections
    }
    assert {
        "cache",
        "cloud",
        "http",
        "message_queue",
    }.issubset(by_category)

    http = next(
        detection
        for detection in detections
        if detection.category == "http"
    )
    assert http.service == "https://payments.example/health"
    assert http.confidence == 0.97
    assert http.file == "service.py"

    cloud = next(
        detection
        for detection in detections
        if detection.category == "cloud"
    )
    assert cloud.service == "AWS s3"
    assert cloud.confidence == 0.95


def test_static_graph_contains_external_dependency_edges(
    tmp_path: Path,
) -> None:
    (tmp_path / "service.py").write_text(
        """
import requests

def call_payment():
    return requests.post("https://payments.example/charge")
""",
        encoding="utf-8",
    )

    graph = StaticGraphBuilder().build(tmp_path)

    external_nodes = [
        node
        for node in graph.nodes.values()
        if node.kind == NodeKind.EXTERNAL_SERVICE
    ]
    assert any(
        node.name == "https://payments.example/charge"
        for node in external_nodes
    )

    relationships = graph.relationships_of_kind(
        RelationshipKind.CONNECTS_TO
    )
    assert relationships
    assert relationships[0].source == "static_external_dependency"
    assert relationships[0].metadata_dict["operation"] == "post"
