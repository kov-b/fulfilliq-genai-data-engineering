"""Redacted append-only audit and local trace sink."""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from fulfilliq.ai.redaction.pii import redact_obj


@dataclass
class AuditEvent:
    event_type: str
    decision: str
    config_versions: dict[str, str]
    summary: dict[str, Any] = field(default_factory=dict)
    error_fingerprint: str | None = None
    ts: float = field(default_factory=time.time)
    trace_id: str = field(default_factory=lambda: uuid.uuid4().hex)


class AuditSink:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self.events: list[AuditEvent] = []

    def append(self, event: AuditEvent) -> str:
        safe = AuditEvent(
            event_type=event.event_type,
            decision=event.decision,
            config_versions=event.config_versions,
            summary=redact_obj(event.summary),
            error_fingerprint=event.error_fingerprint,
            ts=event.ts,
            trace_id=event.trace_id,
        )
        self.events.append(safe)
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(asdict(safe), sort_keys=True) + "\n")
        return safe.trace_id


@dataclass
class Span:
    name: str
    start_ms: float
    end_ms: float | None = None
    attrs: dict[str, Any] = field(default_factory=dict)

    @property
    def duration_ms(self) -> float | None:
        if self.end_ms is None:
            return None
        return self.end_ms - self.start_ms


class LocalTracer:
    def __init__(self) -> None:
        self.spans: list[Span] = []

    def start(self, name: str, **attrs: Any) -> Span:
        span = Span(name=name, start_ms=time.perf_counter() * 1000, attrs=attrs)
        self.spans.append(span)
        return span

    def end(self, span: Span) -> None:
        span.end_ms = time.perf_counter() * 1000
