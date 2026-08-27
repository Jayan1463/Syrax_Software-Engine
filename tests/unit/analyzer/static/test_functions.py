from pathlib import Path

from syrax.analyzer.static.functions import FunctionAnalyzer


def test_function_analyzer(tmp_path: Path):
    source = tmp_path / "service.py"

    source.write_text(
        """
def create_order(user_id, product_id):
    return True


async def process_order(order_id):
    return True


class PaymentService:
    def charge(self, amount):
        return amount
""",
        encoding="utf-8",
    )

    analyzer = FunctionAnalyzer()

    functions = analyzer.analyze(
        source,
        relative_to=tmp_path,
    )

    names = {
        function.qualified_name
        for function in functions
    }

    assert "create_order" in names
    assert "process_order" in names
    assert "PaymentService.charge" in names

    process = next(
        item
        for item in functions
        if item.name == "process_order"
    )

    assert process.is_async is True