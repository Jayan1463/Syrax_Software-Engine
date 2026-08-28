from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class NodeKind(str, Enum):
    PROJECT = "project"
    MODULE = "module"
    FILE = "file"
    CLASS = "class"
    FUNCTION = "function"
    METHOD = "method"
    API = "api"
    DATABASE = "database"
    EXTERNAL_SERVICE = "external_service"
    CONFIGURATION = "configuration"
    ENVIRONMENT_VARIABLE = "environment_variable"
    SERVICE = "service"


@dataclass(frozen=True)
class GraphNode:
    """
    A node in the Syrax knowledge graph.
    """

    id: str
    kind: NodeKind
    name: str
    qualified_name: str | None = None
    file: str | None = None
    line: int | None = None
    column: int | None = None
    metadata: tuple[tuple[str, str], ...] = ()

    @classmethod
    def create(
        cls,
        *,
        kind: NodeKind,
        name: str,
        qualified_name: str | None = None,
        file: str | None = None,
        line: int | None = None,
        column: int | None = None,
        metadata: dict[str, str] | None = None,
    ) -> "GraphNode":
        identifier = cls._build_id(
            kind=kind,
            qualified_name=(
                qualified_name or name
            ),
            file=file,
        )

        normalized_metadata = tuple(
            sorted(
                (
                    str(key),
                    str(value),
                )
                for key, value in (
                    metadata or {}
                ).items()
            )
        )

        return cls(
            id=identifier,
            kind=kind,
            name=name,
            qualified_name=qualified_name,
            file=file,
            line=line,
            column=column,
            metadata=normalized_metadata,
        )

    @staticmethod
    def _build_id(
        *,
        kind: NodeKind,
        qualified_name: str,
        file: str | None,
    ) -> str:
        if file:
            return (
                f"{kind.value}:"
                f"{file}:"
                f"{qualified_name}"
            )

        return (
            f"{kind.value}:"
            f"{qualified_name}"
        )

    @property
    def metadata_dict(self) -> dict[str, str]:
        return dict(self.metadata)
