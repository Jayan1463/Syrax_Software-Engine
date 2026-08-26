from pathlib import Path

from syrax.analyzer.dependency.extractor import (
    DependencyExtractor,
)


def test_dependency_extractor(tmp_path: Path):
    source = tmp_path / "main.py"

    source.write_text(
        """
import os
import json
from pathlib import Path
""",
        encoding="utf-8",
    )

    extractor = DependencyExtractor()

    dependencies = extractor.extract(tmp_path)

    targets = {
        dependency.target
        for dependency in dependencies
    }

    assert "os" in targets
    assert "json" in targets
    assert "pathlib" in targets