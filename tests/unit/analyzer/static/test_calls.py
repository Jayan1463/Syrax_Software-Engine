from pathlib import Path

from syrax.analyzer.static.calls import PythonCallAnalyzer


def test_call_analyzer_builds_call_sites(
    tmp_path: Path,
):
    source = tmp_path / "orders.py"

    source.write_text(
        """
def create_order():
    validate_order()
    payment_service.charge()
    save_order()


def validate_order():
    return True
""",
        encoding="utf-8",
    )

    analyzer = PythonCallAnalyzer()

    calls = analyzer.analyze(
        source,
        relative_to=tmp_path,
    )

    create_order_calls = [
        call
        for call in calls
        if call.caller == "create_order"
    ]

    callees = {
        call.callee
        for call in create_order_calls
    }

    assert "validate_order" in callees
    assert "payment_service.charge" in callees
    assert "save_order" in callees