from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class RelationshipKind(str, Enum):
    CONTAINS = "contains"
    IMPORTS = "imports"
    CALLS = "calls"
    DEFINES = "defines"
    DEPENDS_ON = "depends_on"
    EXPOSES = "exposes"
    USES = "uses"
    CONNECTS_TO = "connects_to"
    CONFIGURES = "configures"
    USED_BY = "used_by"


@dataclass(frozen=True)
class GraphRelationship:
    """
    Directed relationship between two graph nodes.
    """

    source_id: str
    target_id: str
    kind: RelationshipKind
    confidence: float
    source: str
    file: str | None = None
    line: int | None = None
    column: int | None = None
    metadata: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError(
                "confidence must be between 0.0 and 1.0"
            )

        if not self.source_id:
            raise ValueError(
                "source_id cannot be empty"
            )

        if not self.target_id:
            raise ValueError(
                "target_id cannot be empty"
            )

        if not self.source:
            raise ValueError(
                "relationship source cannot be empty"
            )

    @classmethod
    def create(
        cls,
        *,
        source_id: str,
        target_id: str,
        kind: RelationshipKind,
        confidence: float = 1.0,
        source: str = "unknown",
        file: str | None = None,
        line: int | None = None,
        column: int | None = None,
        metadata: dict[str, str] | None = None,
    ) -> "GraphRelationship":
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
            source_id=source_id,
            target_id=target_id,
            kind=kind,
            confidence=confidence,
            source=source,
            file=file,
            line=line,
            column=column,
            metadata=normalized_metadata,
        )

    @property
    def metadata_dict(self) -> dict[str, str]:
        return dict(self.metadata)
