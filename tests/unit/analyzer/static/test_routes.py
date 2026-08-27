from pathlib import Path

from syrax.analyzer.static.routes import APIRouteAnalyzer


def test_fastapi_routes_are_detected(
    tmp_path: Path,
):
    source = tmp_path / "api.py"

    source.write_text(
        """
from fastapi import FastAPI

app = FastAPI()


@app.get("/orders")
def list_orders():
    return []


@app.post("/orders")
async def create_order():
    return {}
""",
        encoding="utf-8",
    )

    analyzer = APIRouteAnalyzer()

    routes = analyzer.analyze(
        source,
        relative_to=tmp_path,
    )

    assert len(routes) == 2

    route_data = {
        (route.method, route.path, route.function)
        for route in routes
    }

    assert (
        "GET",
        "/orders",
        "list_orders",
    ) in route_data

    assert (
        "POST",
        "/orders",
        "create_order",
    ) in route_data