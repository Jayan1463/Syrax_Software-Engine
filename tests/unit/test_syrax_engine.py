from pathlib import Path

from syrax.engine import SyraxEngine


def test_engine_analyzes_repository(tmp_path: Path):
    (tmp_path / "main.py").write_text(
        """
import os

def hello():
    return "hello"
""",
        encoding="utf-8",
    )

    engine = SyraxEngine()

    result = engine.analyze_repository(tmp_path)

    assert result["file_count"] == 1
    assert ".py" in result["extensions"]

    languages = {
        item["name"]
        for item in result["technologies"]
        if item["category"] == "language"
    }

    assert "Python" in languages

    assert result["dependencies"]