from pathlib import Path

from syrax.analyzer.static.resolver import (
    PythonSymbolResolver,
)
from syrax.analyzer.static.symbol import SymbolKind


def test_resolves_same_file_function(
    tmp_path: Path,
):
    source = tmp_path / "orders.py"

    source.write_text(
        """
def validate_order():
    return True


def create_order():
    validate_order()
    return True
""",
        encoding="utf-8",
    )

    resolver = PythonSymbolResolver()

    calls = resolver.resolve_project(tmp_path)

    assert len(calls) == 1

    call = calls[0]

    assert call.caller.name == "create_order"
    assert call.callee.name == "validate_order"
    assert call.callee.kind == SymbolKind.FUNCTION
    assert call.resolution == "exact_local_symbol"
    assert call.confidence == 0.99


def test_resolves_imported_function(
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


def create_order():
    return charge(100)
""",
        encoding="utf-8",
    )

    resolver = PythonSymbolResolver()

    calls = resolver.resolve_project(tmp_path)

    assert len(calls) == 1

    call = calls[0]

    assert call.caller.name == "create_order"
    assert call.callee.name == "charge"
    assert call.callee.module == "payment.service"
    assert call.resolution == "imported_symbol"
    assert call.confidence == 0.97


def test_resolves_class_method(
    tmp_path: Path,
):
    source = tmp_path / "payment.py"

    source.write_text(
        """
class PaymentService:
    def validate(self):
        return True

    def charge(self):
        self.validate()
        return True
""",
        encoding="utf-8",
    )

    resolver = PythonSymbolResolver()

    calls = resolver.resolve_project(tmp_path)

    assert len(calls) == 1

    call = calls[0]

    assert call.caller.name == "charge"
    assert call.caller.kind == SymbolKind.METHOD
    assert call.callee.name == "validate"
    assert call.callee.kind == SymbolKind.METHOD


def test_unresolved_external_call_is_not_falsely_reported(
    tmp_path: Path,
):
    source = tmp_path / "service.py"

    source.write_text(
        """
import requests


def fetch():
    return requests.get("https://example.com")
""",
        encoding="utf-8",
    )

    resolver = PythonSymbolResolver()

    calls = resolver.resolve_project(tmp_path)

    assert calls == []