from __future__ import annotations

import json
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class ManifestResult:
    filename: str
    manifest_type: str
    data: dict[str, Any]


class ManifestReader:
    """Read supported project manifests safely."""

    SUPPORTED = {
        "pyproject.toml": "toml",
        "package.json": "json",
    }

    def read(self, repository: str | Path) -> list[ManifestResult]:
        root = Path(repository).expanduser().resolve()

        if not root.is_dir():
            raise NotADirectoryError(str(root))

        results: list[ManifestResult] = []

        for filename, manifest_type in self.SUPPORTED.items():
            path = root / filename

            if not path.is_file():
                continue

            try:
                if manifest_type == "toml":
                    data = tomllib.loads(
                        path.read_text(
                            encoding="utf-8"
                        )
                    )

                elif manifest_type == "json":
                    data = json.loads(
                        path.read_text(
                            encoding="utf-8"
                        )
                    )

                else:
                    continue

            except (OSError, ValueError, tomllib.TOMLDecodeError):
                continue

            if isinstance(data, dict):
                results.append(
                    ManifestResult(
                        filename=filename,
                        manifest_type=manifest_type,
                        data=data,
                    )
                )

        return results