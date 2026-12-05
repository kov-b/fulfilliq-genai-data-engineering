"""Lazy boto3 transport. Constructed only after the live gate is open."""

from __future__ import annotations

from typing import Any

from fulfilliq.adapters.gate import AdapterClosedError


def _drop_metadata(raw: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in raw.items() if key != "ResponseMetadata"}


class Boto3Transport:
    """Call a boto3 client method. Import happens here so tests need no SDK."""

    simulated = False

    def __init__(self, region: str) -> None:
        try:
            import boto3
        except ImportError as exc:
            raise AdapterClosedError("boto3_unavailable") from exc
        self._boto3 = boto3
        self.region = region
        self._clients: dict[str, Any] = {}

    def invoke(self, service: str, operation: str, payload: dict[str, Any]) -> dict[str, Any]:
        client = self._clients.get(service)
        if client is None:
            client = self._boto3.client(service, region_name=self.region)
            self._clients[service] = client
        method = getattr(client, operation, None)
        if method is None:
            raise AdapterClosedError("operation_unavailable")
        result = method(**payload)
        if not isinstance(result, dict):
            raise AdapterClosedError("unexpected_client_result")
        return _drop_metadata(result)
