from pathlib import Path

from syrax.graph.builder.static import (
    StaticGraphBuilder,
)
from syrax.graph.schema.nodes import (
    NodeKind,
)
from syrax.graph.schema.relationships import (
    RelationshipKind,
)


def test_static_graph_contains_symbols_and_calls(
    tmp_path: Path,
):
    payment_dir = tmp_path / "payment"
    payment_dir.mkdir()

    (payment_dir / "__init__.py").write_text(
        "",
        encoding="utf-8",
    )

    (payment_dir / "service.py").write_text(
        """
def charge(amount):
    return amount
""",
        encoding="utf-8",
    )

    orders = tmp_path / "orders.py"

    orders.write_text(
        """
from payment.service import charge


def validate_order():
    return True


def create_order():
    validate_order()
    return charge(100)
""",
        encoding="utf-8",
    )

    builder = StaticGraphBuilder()

    graph = builder.build(tmp_path)

    assert graph.node_count > 0

    function_nodes = [
        node
        for node in graph.nodes.values()
        if node.kind == NodeKind.FUNCTION
    ]

    function_names = {
        node.name
        for node in function_nodes
    }

    assert "validate_order" in function_names
    assert "create_order" in function_names
    assert "charge" in function_names

    call_relationships = (
        graph.relationships_of_kind(
            RelationshipKind.CALLS
        )
    )

    assert len(call_relationships) == 2

    create_order = next(
        node
        for node in function_nodes
        if node.name == "create_order"
    )

    validate_order = next(
        node
        for node in function_nodes
        if node.name == "validate_order"
    )

    charge = next(
        node
        for node in function_nodes
        if node.name == "charge"
    )

    targets = {
        relationship.target_id
        for relationship in call_relationships
        if relationship.source_id
        == create_order.id
    }

    assert validate_order.id in targets
    assert charge.id in targets


def test_static_graph_contains_import_relationship(
    tmp_path: Path,
):
    (tmp_path / "service.py").write_text(
        """
def charge():
    return True
""",
        encoding="utf-8",
    )

    (tmp_path / "orders.py").write_text(
        """
from service import charge


def create_order():
    return charge()
""",
        encoding="utf-8",
    )

    builder = StaticGraphBuilder()

    graph = builder.build(tmp_path)

    imports = graph.relationships_of_kind(
        RelationshipKind.IMPORTS
    )

    assert len(imports) >= 1

    dependencies = graph.relationships_of_kind(
        RelationshipKind.DEPENDS_ON
    )

    assert len(dependencies) >= 1


def test_external_imports_are_not_project_modules(
    tmp_path: Path,
):
    (tmp_path / "service.py").write_text(
        """
import requests


def fetch():
    return requests.get("https://example.com")
""",
        encoding="utf-8",
    )

    builder = StaticGraphBuilder()

    graph = builder.build(tmp_path)

    modules = [
        node
        for node in graph.nodes.values()
        if node.kind == NodeKind.MODULE
    ]

    module_names = {
        node.qualified_name
        for node in modules
    }

    assert "service" in module_names
    assert "requests" not in module_names