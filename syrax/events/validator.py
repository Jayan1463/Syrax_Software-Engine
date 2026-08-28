from __future__ import annotations

from datetime import datetime
from typing import Any

from syrax.events.types import CanonicalEvent


class EventValidationError(ValueError):
    """Raised when an event violates the canonical Syrax schema."""


class EventValidator:
    """Strong validation for canonical events."""

    REQUIRED_TEXT_FIELDS = {
        "source",
        "actor",
        "target",
        "operation",
    }

    def validate(
        self,
        event: CanonicalEvent,
    ) -> None:
        if not isinstance(event.timestamp, datetime):
            raise EventValidationError(
                "timestamp must be a datetime"
            )

        if event.timestamp.tzinfo is None:
            raise EventValidationError(
                "timestamp must be timezone-aware"
            )

        for field_name in self.REQUIRED_TEXT_FIELDS:
            value = getattr(
                event,
                field_name,
            )
            if not isinstance(value, str) or not value.strip():
                raise EventValidationError(
                    f"{field_name} must be a non-empty string"
                )

        if event.duration_ms is not None and event.duration_ms < 0:
            raise EventValidationError(
                "duration_ms must be non-negative"
            )

        if not isinstance(event.metadata, dict):
            raise EventValidationError(
                "metadata must be a dictionary"
            )

        self._validate_optional_identifier(
            "trace_id",
            event.trace_id,
        )
        self._validate_optional_identifier(
            "span_id",
            event.span_id,
        )
        self._validate_optional_identifier(
            "correlation_id",
            event.correlation_id,
        )

        if event.provenance is not None:
            self._validate_provenance(event.provenance)

    @staticmethod
    def _validate_optional_identifier(
        name: str,
        value: str | None,
    ) -> None:
        if value is not None and not value.strip():
            raise EventValidationError(
                f"{name} must not be blank"
            )

    @staticmethod
    def _validate_provenance(provenance: Any) -> None:
        if not provenance.source.strip():
            raise EventValidationError(
                "provenance source must be non-empty"
            )

        if not 0.0 <= provenance.confidence <= 1.0:
            raise EventValidationError(
                "provenance confidence must be between 0.0 and 1.0"
            )

        if provenance.line is not None and provenance.line < 1:
            raise EventValidationError(
                "provenance line must be positive"
            )
