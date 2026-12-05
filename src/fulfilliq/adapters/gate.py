"""Fail-closed gate for optional AWS adapters.

A live network call is permitted only when configuration explicitly enables
the adapter and network access, a region is set, cross-Region routing is
either off or reviewed, and a credential signal is present. An injected
transport is an offline stand-in and is not an AWS call.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

CLOSED = "closed"
READY = "ready"

_GEO_PREFIXES = ("us.", "eu.", "apac.", "global.")


class AdapterClosedError(RuntimeError):
    """Raised when a live client would have to run but the gate is closed."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


@dataclass(frozen=True)
class GateDecision:
    state: str
    reason: str
    region: str | None
    live: bool

    @property
    def ready(self) -> bool:
        return self.state == READY


def credentials_present(env: Mapping[str, str]) -> bool:
    """Return whether the environment names a credential source.

    Values are never read into logs or return payloads. Presence of a
    profile or key pair is not proof the credentials work.
    """

    if env.get("AWS_ACCESS_KEY_ID") and env.get("AWS_SECRET_ACCESS_KEY"):
        return True
    if env.get("AWS_PROFILE"):
        return True
    if env.get("AWS_CONTAINER_CREDENTIALS_RELATIVE_URI"):
        return True
    if env.get("AWS_CONTAINER_CREDENTIALS_FULL_URI"):
        return True
    if env.get("AWS_WEB_IDENTITY_TOKEN_FILE") and env.get("AWS_ROLE_ARN"):
        return True
    return False


def cross_region_requested(
    model_id: str | None,
    inference_profile: str | None,
    flag: bool,
) -> bool:
    """Treat geographic inference profiles as cross-Region unless reviewed."""

    if flag:
        return True
    for value in (model_id, inference_profile):
        if not value:
            continue
        lowered = value.strip().lower()
        if lowered.startswith(_GEO_PREFIXES):
            return True
        if ":bedrock:" in lowered and "/inference-profile/" in lowered:
            return True
    return False


def decide_gate(
    *,
    enabled: bool,
    allow_network: bool,
    region: str | None,
    env: Mapping[str, str] | None = None,
    transport_injected: bool = False,
    cross_region: bool = False,
    cross_region_reviewed: bool = False,
    credential_probe: Callable[[Mapping[str, str]], bool] | None = None,
) -> GateDecision:
    source: Mapping[str, str] = env if env is not None else os.environ
    probe = credential_probe or credentials_present
    if not enabled:
        return GateDecision(CLOSED, "aws_disabled", region, False)
    if not region:
        return GateDecision(CLOSED, "missing_region", None, False)
    if cross_region and not cross_region_reviewed:
        return GateDecision(CLOSED, "cross_region_not_reviewed", region, False)
    if transport_injected:
        return GateDecision(READY, "injected_transport", region, False)
    if not allow_network:
        return GateDecision(CLOSED, "network_not_explicitly_enabled", region, False)
    if not probe(source):
        return GateDecision(CLOSED, "credentials_absent", region, False)
    return GateDecision(READY, "live_gate_open", region, True)


class RecordingTransport:
    """In-memory stand-in for a cloud client. Records calls and returns canned responses."""

    simulated = True

    def __init__(
        self,
        responses: list[dict[str, Any]] | None = None,
        handler: Callable[[str, str, dict[str, Any]], dict[str, Any]] | None = None,
    ) -> None:
        self.calls: list[dict[str, Any]] = []
        self._responses = list(responses or [])
        self._handler = handler

    def invoke(self, service: str, operation: str, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls.append({"service": service, "operation": operation, "payload": payload})
        if self._handler is not None:
            return self._handler(service, operation, payload)
        if not self._responses:
            raise RuntimeError(f"no simulated response for {service}.{operation}")
        return self._responses.pop(0)
