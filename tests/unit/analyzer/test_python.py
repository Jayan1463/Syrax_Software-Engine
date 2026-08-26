from pathlib import Path

from syrax.analyzer.language.python import (
    PythonLanguageAnalyzer,
)


def test_python_analyzer_extracts_structure(tmp_path: Path):
    source = tmp_path / "example.py"

    source.write_text(
        """
import os
import json

class UserService:
    pass

def create_user():
    return {}
""",
        encoding="utf-8",
    )

    analyzer = PythonLanguageAnalyzer()
    result = analyzer.analyze(source)

    assert result["language"] == "Python"
    assert "os" in result["imports"]
    assert "json" in result["imports"]
    assert "UserService" in result["classes"]
    assert "create_user" in result["functions"]