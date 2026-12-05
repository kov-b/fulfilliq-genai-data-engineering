"""Optional Amazon Bedrock Runtime adapter.

Offline tests inject a transport or leave `aws.enabled` false. Either path
sets `aws_call` false. A live `boto3` client is built only after the gate
opens. Model IDs come from configuration. Guardrails do not authorize tools.
"""

from __future__ import annotations

from typing import Any

from fulfilliq.adapters.boto3_transport import Boto3Transport
from fulfilliq.adapters.gate import (
    AdapterClosedError,
    GateDecision,
    cross_region_requested,
    decide_gate,
)
from fulfilliq.ai.providers.base import StructuredResponse
from fulfilliq.ai.providers.fake import FakeEmbeddingProvider
from fulfilliq.ai.redaction.pii import redact_text
from fulfilliq.ai.tools.registry import FORBIDDEN_TOOLS, READ_ONLY_TOOLS


def _aws(config: dict[str, Any] | None) -> tuple[dict[str, Any], dict[str, Any]]:
    aws = (config or {}).get("aws") or {}
    bedrock = aws.get("bedrock") or {}
    return aws, bedrock


class BedrockConverseProvider:
    """Bedrock Runtime `converse` behind the shared fail-closed gate."""

    def __init__(
        self,
        model_id: str | None = None,
        region: str | None = None,
        *,
        config: dict[str, Any] | None = None,
        transport: Any | None = None,
        env: dict[str, str] | None = None,
    ) -> None:
        aws, bedrock = _aws(config)
        self.model_id = model_id if model_id is not None else bedrock.get("model_id")
        self.region = region if region is not None else aws.get("region")
        self.inference_profile = bedrock.get("inference_profile")
        self.enabled = bool(aws.get("enabled", False))
        self.allow_network = bool(aws.get("allow_network", False))
        self.cross_region_flag = bool(aws.get("cross_region_inference", False))
        self.cross_region_reviewed = bool(aws.get("cross_region_reviewed", False))
        self.max_tokens = int(bedrock.get("max_tokens", 512))
        self.temperature = float(bedrock.get("temperature", 0))
        self.guardrail_id = bedrock.get("guardrail_id")
        self.guardrail_version = bedrock.get("guardrail_version")
        self.guardrail_checked = bool(bedrock.get("guardrail_compatibility_checked", False))
        self.transport = transport
        self.env = env
        self.provider_id = "amazon-bedrock"

    def _gate(self) -> GateDecision:
        return decide_gate(
            enabled=self.enabled,
            allow_network=self.allow_network,
            region=self.region,
            env=self.env,
            transport_injected=self.transport is not None,
            cross_region=cross_region_requested(
                self.model_id, self.inference_profile, self.cross_region_flag
            ),
            cross_region_reviewed=self.cross_region_reviewed,
        )

    def _closed(self, request: dict[str, Any], reason: str) -> StructuredResponse:
        return StructuredResponse(
            text=(
                "Bedrock adapter is closed. No AWS call was made. "
                f"Reason: {reason}."
            ),
            citations=list(request.get("citations") or []),
            model_id=self.model_id or "unconfigured",
            provider_id=self.provider_id,
            prompt_version=request.get("prompt_version", "unavailable"),
            mode="offline",
            metadata={"aws_call": False, "reason": reason, "transport": "none"},
        )

    def _tool_problem(self, request: dict[str, Any]) -> str | None:
        tools = request.get("tools") or []
        if not isinstance(tools, list):
            return "tool_config_invalid"
        for tool in tools:
            if not isinstance(tool, dict):
                return "tool_config_invalid"
            name = tool.get("name")
            if name in FORBIDDEN_TOOLS or name not in READ_ONLY_TOOLS:
                return "tool_not_allowlisted"
            if not isinstance(tool.get("inputSchema"), dict):
                return "tool_schema_missing"
        choice = request.get("tool_choice")
        if isinstance(choice, str) and (choice in FORBIDDEN_TOOLS or choice not in READ_ONLY_TOOLS):
            return "tool_not_allowlisted"
        return None

    def build_converse_payload(self, request: dict[str, Any]) -> tuple[dict[str, Any], int]:
        question = str(request.get("question") or request.get("text") or "")
        redacted, count = redact_text(question)
        model = self.inference_profile or self.model_id
        payload: dict[str, Any] = {
            "modelId": model,
            "messages": [{"role": "user", "content": [{"text": redacted}]}],
            "inferenceConfig": {"maxTokens": self.max_tokens, "temperature": self.temperature},
        }
        system = request.get("system")
        if system:
            redacted_system, extra = redact_text(str(system))
            count += extra
            payload["system"] = [{"text": redacted_system}]
        tools = request.get("tools") or []
        if tools:
            payload["toolConfig"] = {
                "tools": [
                    {
                        "toolSpec": {
                            "name": tool["name"],
                            "description": tool.get("description") or "read-only tool",
                            "inputSchema": {"json": tool["inputSchema"]},
                        }
                    }
                    for tool in tools
                ]
            }
        return payload, count

    def _invoke(
        self,
        gate: GateDecision,
        operation: str,
        payload: dict[str, Any],
    ) -> tuple[dict[str, Any], str]:
        if not gate.ready:
            raise AdapterClosedError(gate.reason)
        if self.transport is not None:
            return self.transport.invoke("bedrock-runtime", operation, payload), "injected"
        if not gate.live or not gate.region:
            raise AdapterClosedError(gate.reason)
        try:
            client = Boto3Transport(gate.region)
        except AdapterClosedError:
            raise
        return client.invoke("bedrock-runtime", operation, payload), "boto3"

    def complete(self, request: dict[str, Any]) -> StructuredResponse:
        problem = self._tool_problem(request)
        if problem:
            return self._closed(request, problem)
        if self.guardrail_id and not self.guardrail_checked:
            return self._closed(request, "guardrail_compatibility_unverified")
        if not (self.inference_profile or self.model_id):
            closed = self._closed(request, "missing_model_id")
            if not self.enabled:
                closed.metadata["reason"] = "aws_disabled"
            return closed

        gate = self._gate()
        if not gate.ready:
            return self._closed(request, gate.reason)

        trace_id = request.get("trace_id")
        prompt_version = request.get("prompt_version", "unavailable")
        citations = list(request.get("citations") or [])
        aws_call = False
        transport_name = "injected"
        try:
            if self.guardrail_id:
                question = str(request.get("question") or request.get("text") or "")
                redacted, _ = redact_text(question)
                guard_payload = {
                    "guardrailIdentifier": self.guardrail_id,
                    "guardrailVersion": self.guardrail_version or "DRAFT",
                    "source": "INPUT",
                    "content": [{"text": {"text": redacted}}],
                }
                guard_raw, transport_name = self._invoke(gate, "apply_guardrail", guard_payload)
                aws_call = transport_name == "boto3"
                action = str(guard_raw.get("action") or "NONE")
                if action != "NONE":
                    return StructuredResponse(
                        text="Bedrock guardrail intervened. No model completion was requested.",
                        citations=citations,
                        model_id=self.model_id or "configured",
                        provider_id=self.provider_id,
                        prompt_version=prompt_version,
                        mode="offline" if not aws_call else "aws-integration",
                        metadata={
                            "aws_call": aws_call,
                            "transport": transport_name,
                            "guardrail_action": action,
                            "assessments_retained": False,
                            "trace_id": trace_id,
                            "tool_execution": "not_performed",
                        },
                    )

            payload, redaction_count = self.build_converse_payload(request)
            raw, transport_name = self._invoke(gate, "converse", payload)
            aws_call = transport_name == "boto3"
        except AdapterClosedError as exc:
            return self._closed(request, exc.reason)

        text, pending = _read_converse(raw)
        rejected = any(name not in READ_ONLY_TOOLS or name in FORBIDDEN_TOOLS for name in pending)
        if rejected:
            text = (
                "Model requested a tool that is not in the read-only registry. "
                "No tool was executed."
            )
        elif pending and not text:
            text = "Model requested a read-only tool. The provider did not execute it."

        usage = raw.get("usage") or {}
        return StructuredResponse(
            text=text,
            citations=citations,
            model_id=str(self.inference_profile or self.model_id),
            provider_id=self.provider_id,
            prompt_version=prompt_version,
            input_tokens=usage.get("inputTokens"),
            output_tokens=usage.get("outputTokens"),
            mode="aws-integration" if aws_call else "offline",
            metadata={
                "aws_call": aws_call,
                "transport": transport_name,
                "reason": "converse_ok" if not rejected else "tool_not_allowlisted",
                "redaction_count": redaction_count,
                "trace_id": trace_id,
                "pending_tool_requests": [{"name": name} for name in pending],
                "tool_execution": "refused_inside_provider",
                "assessments_retained": False,
            },
        )


def _read_converse(raw: dict[str, Any]) -> tuple[str, list[str]]:
    message = (raw.get("output") or {}).get("message") or {}
    parts = message.get("content") or []
    texts: list[str] = []
    tools: list[str] = []
    for part in parts:
        if not isinstance(part, dict):
            continue
        if "text" in part and isinstance(part["text"], str):
            texts.append(part["text"])
        tool_use = part.get("toolUse")
        if isinstance(tool_use, dict) and tool_use.get("name"):
            tools.append(str(tool_use["name"]))
    return "\n".join(texts).strip(), tools


class BedrockEmbeddingProvider:
    """Embedding interface compatible with a configured Bedrock embedding model.

    The default path is the deterministic local embedder. A live invoke uses
    the configured body field and never runs unless the gate is open.
    """

    def __init__(
        self,
        *,
        config: dict[str, Any] | None = None,
        transport: Any | None = None,
        env: dict[str, str] | None = None,
    ) -> None:
        aws, bedrock = _aws(config)
        self.model_id = bedrock.get("embedding_model_id")
        self.body_field = str(bedrock.get("embedding_body_field") or "inputText")
        self.region = aws.get("region")
        self.enabled = bool(aws.get("enabled", False))
        self.allow_network = bool(aws.get("allow_network", False))
        self.cross_region_reviewed = bool(aws.get("cross_region_reviewed", False))
        self.cross_region_flag = bool(aws.get("cross_region_inference", False))
        self.transport = transport
        self.env = env
        self.local = FakeEmbeddingProvider()
        self.last_metadata: dict[str, Any] = {"aws_call": False, "mode": "offline"}

    def embed(self, texts: list[str]) -> list[list[float]]:
        gate = decide_gate(
            enabled=self.enabled,
            allow_network=self.allow_network,
            region=self.region,
            env=self.env,
            transport_injected=self.transport is not None,
            cross_region=cross_region_requested(self.model_id, None, self.cross_region_flag),
            cross_region_reviewed=self.cross_region_reviewed,
        )
        if not self.enabled and self.transport is None:
            vectors = self.local.embed(texts)
            self.last_metadata = {
                "aws_call": False,
                "mode": "offline",
                "provider_id": "fake-offline",
                "reason": "aws_disabled",
            }
            return vectors
        if not gate.ready or not self.model_id:
            reason = gate.reason if self.model_id else "missing_embedding_model_id"
            if not gate.ready:
                reason = gate.reason
            self.last_metadata = {"aws_call": False, "mode": "offline", "reason": reason}
            raise AdapterClosedError(reason)

        hosted: list[list[float]] = []
        transport_name = "injected"
        for text in texts:
            redacted, _ = redact_text(text)
            payload = {"modelId": self.model_id, "body": {self.body_field: redacted}}
            if self.transport is not None:
                raw = self.transport.invoke("bedrock-runtime", "invoke_model", payload)
                transport_name = "injected"
            else:
                if not gate.live or not gate.region:
                    raise AdapterClosedError(gate.reason)
                raw = Boto3Transport(gate.region).invoke("bedrock-runtime", "invoke_model", payload)
                transport_name = "boto3"
            embedding = raw.get("embedding")
            if not isinstance(embedding, list):
                raise AdapterClosedError("embedding_response_invalid")
            hosted.append([float(v) for v in embedding])
        self.last_metadata = {
            "aws_call": transport_name == "boto3",
            "mode": "aws-integration" if transport_name == "boto3" else "offline",
            "transport": transport_name,
            "provider_id": "amazon-bedrock",
            "reason": "injected_transport" if transport_name == "injected" else "live_embed",
        }
        return hosted
