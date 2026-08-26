from pathlib import Path

from syrax.analyzer.repository.scanner import RepositoryScanner


def test_scanner_discovers_files(tmp_path: Path):
    source = tmp_path / "main.py"
    source.write_text(
        "print('hello')",
        encoding="utf-8",
    )

    ignored = tmp_path / ".git" / "config"
    ignored.parent.mkdir()
    ignored.write_text(
        "ignored",
        encoding="utf-8",
    )

    scanner = RepositoryScanner()
    result = scanner.scan(tmp_path)

    assert result.file_count == 1
    assert result.files[0].relative_path == "main.py"
    assert result.extensions == {".py": 1}