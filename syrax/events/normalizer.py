from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from syrax.events.types import (
    CanonicalEvent,
    EventCategory,
    EventProvenance,
    EventStatus,
)


class EventNormalizer:
    """Normalize collector and API payloads into CanonicalEvent."""

    def normalize(
        self,
        payload: dict[str, Any],
    ) -> CanonicalEvent:
        category = EventCategory(payload["category"])
        timestamp = self._timestamp(payload.get("timestamp"))
        status = self._status(payload.get("status"))
        duration_ms = self._duration_ms(payload)
        provenance = self._provenance(payload.get("provenance"))

        return CanonicalEvent.create(
            timestamp=timestamp,
            category=category,
            source=self._required_text(payload, "source"),
            actor=self._required_text(payload, "actor"),
            target=self._required_text(payload, "target"),
            operation=self._required_text(payload, "operation"),
            duration_ms=duration_ms,
            status=status,
            metadata=dict(payload.get("metadata") or {}),
            trace_id=payload.get("trace_id"),
            span_id=payload.get("span_id"),
            correlation_id=payload.get("correlation_id"),
            provenance=provenance,
        )

    def normalize_http(
        self,
        payload: dict[str, Any],
    ) -> CanonicalEvent:
        method = str(payload.get("method", "")).upper()
        path = self._required_text(payload, "path")
        service = self._required_text(payload, "service")

        return CanonicalEvent.create(
            timestamp=self._timestamp(payload.get("timestamp")),
            category=EventCategory.HTTP,
            source=service,
            actor=str(payload.get("client") or "unknown"),
            target=path,
            operation=method,
            duration_ms=self._duration_ms(payload),
            status=self._status(payload.get("status")),
            metadata={
                "status_code": payload.get("status_code"),
                **dict(payload.get("metadata") or {}),
            },
            trace_id=payload.get("trace_id"),
            span_id=payload.get("span_id"),
            correlation_id=payload.get("correlation_id"),
            provenance=self._provenance(payload.get("provenance")),
        )

    def normalize_database(
        self,
        payload: dict[str, Any],
    ) -> CanonicalEvent:
        return CanonicalEvent.create(
            timestamp=self._timestamp(payload.get("timestamp")),
            category=EventCategory.DATABASE,
            source=self._required_text(payload, "service"),
            actor=self._required_text(payload, "service"),
            target=self._required_text(payload, "database"),
            operation=self._required_text(payload, "operation"),
            duration_ms=self._duration_ms(payload),
            status=self._status(payload.get("status")),
            metadata=dict(payload.get("metadata") or {}),
            trace_id=payload.get("trace_id"),
            span_id=payload.get("span_id"),
            correlation_id=payload.get("correlation_id"),
            provenance=self._provenance(payload.get("provenance")),
        )

    def normalize_otel_span(
        self,
        payload: dict[str, Any],
    ) -> CanonicalEvent:
        attributes = dict(payload.get("attributes") or {})
        service = str(
            payload.get("service_name")
            or attributes.get("service.name")
            or "unknown"
        )

        return CanonicalEvent.create(
            timestamp=self._timestamp(
                payload.get("timestamp")
                or payload.get("start_time")
            ),
            category=EventCategory.TRACE,
            source=service,
            actor=service,
            target=str(
                attributes.get("http.target")
                or attributes.get("db.name")
                or payload.get("name")
                or "unknown"
            ),
            operation=str(payload.get("name") or "span"),
            duration_ms=self._duration_ms(payload),
            status=self._status(
                payload.get("status")
                or attributes.get("otel.status_code")
            ),
            metadata=attributes,
            trace_id=payload.get("trace_id"),
            span_id=payload.get("span_id"),
            correlation_id=payload.get("correlation_id"),
            provenance=EventProvenance(
                source="opentelemetry",
                collector="otel",
                confidence=1.0,
            ),
        )

    @staticmethod
    def _required_text(
        payload: dict[str, Any],
        key: str,
    ) -> str:
        value = payload.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"{key} must be a non-empty string"
            )
        return value

    @staticmethod
    def _timestamp(value: Any) -> datetime:
        if value is None:
            return datetime.now(timezone.utc)

        if isinstance(value, datetime):
            if value.tzinfo is None:
                return value.replace(tzinfo=timezone.utc)
            return value

        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(
                float(value),
                tz=timezone.utc,
            )

        if isinstance(value, str):
            normalized = value.replace("Z", "+00:00")
            parsed = datetime.fromisoformat(normalized)
            if parsed.tzinfo is None:
                return parsed.replace(tzinfo=timezone.utc)
            return parsed

        raise ValueError(
            "timestamp must be datetime, ISO string, epoch, or omitted"
        )

    @staticmethod
    def _status(value: Any) -> EventStatus:
        if value is None:
            return EventStatus.UNKNOWN

        if isinstance(value, int):
            return (
                EventStatus.ERROR
                if value >= 500
                else EventStatus.OK
            )

        normalized = str(value).strip().lower()
        if normalized in {
            "ok",
            "success",
            "200",
            "2xx",
            "unset",
        }:
            return EventStatus.OK
        if normalized in {
            "error",
            "failed",
            "failure",
            "exception",
        }:
            return EventStatus.ERROR
        if normalized == "timeout":
            return EventStatus.TIMEOUT
        if normalized in {
            "cancelled",
            "canceled",
        }:
            return EventStatus.CANCELLED
        return EventStatus.UNKNOWN

    @staticmethod
    def _duration_ms(
        payload: dict[str, Any],
    ) -> float | None:
        if "duration_ms" in payload:
            return float(payload["duration_ms"])

        if "duration" in payload:
            return float(payload["duration"])

        if "duration_ns" in payload:
            return float(payload["duration_ns"]) / 1_000_000

        return None

    @staticmethod
    def _provenance(
        value: Any,
    ) -> EventProvenance | None:
        if value is None:
            return None

        if isinstance(value, EventProvenance):
            return value

        if not isinstance(value, dict):
            raise ValueError(
                "provenance must be a dictionary"
            )

        return EventProvenance(
            source=str(value["source"]),
            collector=value.get("collector"),
            file=value.get("file"),
            line=value.get("line"),
            confidence=float(value.get("confidence", 1.0)),
        )
