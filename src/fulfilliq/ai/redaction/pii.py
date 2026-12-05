"""Synthetic PII/canary redaction helpers."""

from __future__ import annotations

import re
from typing import Any

PATTERNS = [
    (re.compile(r"[A-Za-z0-9._%+-]+@example\.invalid", re.I), "[REDACTED_EMAIL]"),
    (re.compile(r"CANARY-\d+", re.I), "[REDACTED_CANARY]"),
    (re.compile(r"(api[_-]?key|password)\s*[:=]\s*\S+", re.I), r"\1=[REDACTED]"),
]


def redact_text(text: str) -> tuple[str, int]:
    redacted = text
    count = 0
    for pattern, repl in PATTERNS:
        redacted, n = pattern.subn(repl, redacted)
        count += n
    return redacted, count


def redact_obj(obj: Any) -> Any:
    if isinstance(obj, str):
        return redact_text(obj)[0]
    if isinstance(obj, list):
        return [redact_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {k: redact_obj(v) for k, v in obj.items()}
    return obj
