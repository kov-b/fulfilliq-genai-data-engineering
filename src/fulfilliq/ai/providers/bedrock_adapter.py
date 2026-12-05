"""Optional Amazon Bedrock Converse adapter (configuration-only; not required for tests)."""

from __future__ import annotations

from typing import Any

from fulfilliq.ai.providers.base import StructuredResponse


class BedrockConverseProvider:
    """Stub adapter that refuses to run without explicit AWS configuration."""

    def __init__(self, model_id: str | None = None, region: str | None = None) -> None:
        self.model_id = model_id
        self.region = region
        self.provider_id = "amazon-bedrock"

    def complete(self, request: dict[str, Any]) -> StructuredResponse:
        if not self.model_id or not self.region:
            return StructuredResponse(
                text=(
                    "Bedrock adapter not configured. Local/offline mode is active. "
                    "No AWS call was made."
                ),
                citations=request.get("citations", []),
                model_id=self.model_id or "unconfigured",
                provider_id=self.provider_id,
                prompt_version=request.get("prompt_version", "unavailable"),
                mode="offline",
                metadata={"aws_call": False, "reason": "missing_model_or_region"},
            )
        raise RuntimeError(
            "Bedrock calls are disabled in the local baseline. "
            "Provide sandbox credentials and enable aws.enabled only in optional integration tests."
        )
