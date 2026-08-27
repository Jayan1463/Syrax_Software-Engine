from pathlib import Path

from syrax.analyzer.static.python_ast import (
    PythonASTAnalyzer,
)


def test_python_ast_extracts_program_structure(
    tmp_path: Path,
):
    source = tmp_path / "orders.py"

    source.write_text(
        """
import os
from pathlib import Path


class OrderService:
    def create_order(self, user_id):
        return save_order(user_id)


async def process_order(order_id):
    return create_payment(order_id)
""",
        encoding="utf-8",
    )

    analyzer = PythonASTAnalyzer()

    result = analyzer.analyze(
        source,
        relative_to=tmp_path,
    )

    assert result.file == "orders.py"

    assert {item.module for item in result.imports} == {
        "os",
        "pathlib",
    }

    assert "OrderService" in {
        item.name for item in result.classes
    }

    function_names = {
        item.qualified_name
        for item in result.functions
    }

    assert "OrderService.create_order" in function_names
    assert "process_order" in function_names

    async_functions = {
        item.name
        for item in result.functions
        if item.is_async
    }

    assert "process_order" in async_functions