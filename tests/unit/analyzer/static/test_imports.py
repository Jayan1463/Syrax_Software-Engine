from pathlib import Path

from syrax.analyzer.static.imports import ImportAnalyzer


def test_import_analyzer(tmp_path: Path):
    source = tmp_path / "main.py"

    source.write_text(
        """
import os
import requests as http
from pathlib import Path
""",
        encoding="utf-8",
    )

    analyzer = ImportAnalyzer()

    result = analyzer.analyze(
        source,
        relative_to=tmp_path,
    )

    assert len(result) == 3

    modules = {item.module for item in result}

    assert modules == {
        "os",
        "requests",
        "pathlib",
    }

    requests_import = next(
        item
        for item in result
        if item.module == "requests"
    )

    assert requests_import.alias == "http"