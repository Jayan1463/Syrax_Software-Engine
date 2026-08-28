from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class EventCategory(str, Enum):
    HTTP = "http"
    DATABASE = "database"
    TRACE = "trace"
    METRIC = "metric"
    LOG = "log"
    NETWORK = "network"
    PROCESS = "process"
    DEPLOYMENT = "deployment"
    CONFIGURATION = "configuration"
    ERROR = "error"


class EventStatus(str, Enum):
    OK = "ok"
    ERROR = "error"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class EventProvenance:
    source: str
    collector: str | None = None
    file: str | None = None
    line: int | None = None
    confidence: float = 1.0


@dataclass(frozen=True, slots=True)
class CanonicalEvent:
    timestamp: datetime
    category: EventCategory
    source: str
    actor: str
    target: str
    operation: str
    duration_ms: float | None
    status: EventStatus
    metadata: dict[str, Any] = field(default_factory=dict)
    trace_id: str | None = None
    span_id: str | None = None
    correlation_id: str | None = None
    provenance: EventProvenance | None = None

    @classmethod
    def create(
        cls,
        *,
        timestamp: datetime | None = None,
        category: EventCategory | str,
        source: str,
        actor: str,
        target: str,
        operation: str,
        duration_ms: float | int | None = None,
        status: EventStatus | str = EventStatus.UNKNOWN,
        metadata: dict[str, Any] | None = None,
        trace_id: str | None = None,
        span_id: str | None = None,
        correlation_id: str | None = None,
        provenance: EventProvenance | None = None,
    ) -> "CanonicalEvent":
        event = cls(
            timestamp=timestamp
            or datetime.now(timezone.utc),
            category=EventCategory(category),
            source=source,
            actor=actor,
            target=target,
            operation=operation,
            duration_ms=(
                float(duration_ms)
                if duration_ms is not None
                else None
            ),
            status=EventStatus(status),
            metadata=dict(metadata or {}),
            trace_id=trace_id,
            span_id=span_id,
            correlation_id=correlation_id,
            provenance=provenance,
        )
        event.validate()
        return event

    def validate(self) -> None:
        from syrax.events.validator import EventValidator

        EventValidator().validate(self)

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp.isoformat(),
            "category": self.category.value,
            "source": self.source,
            "actor": self.actor,
            "target": self.target,
            "operation": self.operation,
            "duration_ms": self.duration_ms,
            "status": self.status.value,
            "metadata": self.metadata,
            "trace_id": self.trace_id,
            "span_id": self.span_id,
            "correlation_id": self.correlation_id,
            "provenance": (
                {
                    "source": self.provenance.source,
                    "collector": self.provenance.collector,
                    "file": self.provenance.file,
                    "line": self.provenance.line,
                    "confidence": self.provenance.confidence,
                }
                if self.provenance is not None
                else None
            ),
        }
