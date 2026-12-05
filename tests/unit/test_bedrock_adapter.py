"""Bedrock adapter contract tests. Injected transports are not AWS calls."""

import json

import pytest

from fulfilliq.adapters.gate import AdapterClosedError, RecordingTransport
from fulfilliq.ai.providers.bedrock_adapter import BedrockConverseProvider, BedrockEmbeddingProvider
from fulfilliq.config import load_config


def _config(**overrides):
    cfg = load_config()
    aws = dict(cfg["aws"])
    aws.update(overrides.pop("aws", {}))
    bedrock = dict(aws.get("bedrock") or {})
    bedrock.update(overrides.pop("bedrock", {}))
    aws["bedrock"] = bedrock
    cfg = dict(cfg)
    cfg["aws"] = aws
    return cfg


def test_default_provider_makes_no_call() -> None:
    provider = BedrockConverseProvider(config=load_config(), env={})
    response = provider.complete(
        {"question": "What is OEE?", "prompt_version": "rag_answer.v1.0.0"}
    )
    assert response.metadata["aws_call"] is False
    assert response.metadata["reason"] == "aws_disabled"
    assert response.mode == "offline"
    assert "No AWS call was made" in response.text


def test_enabled_without_credentials_does_not_build_client(monkeypatch) -> None:
    def _boom(*_args, **_kwargs):
        raise AssertionError("boto3 transport constructed")

    monkeypatch.setattr(
        "fulfilliq.ai.providers.bedrock_adapter.Boto3Transport",
        _boom,
    )
    cfg = _config(aws={"enabled": True, "allow_network": True, "region": "us-west-2"})
    cfg["aws"]["bedrock"]["model_id"] = "example-model"
    provider = BedrockConverseProvider(config=cfg, env={})
    response = provider.complete({"question": "hello", "prompt_version": "rag_answer.v1.0.0"})
    assert response.metadata["aws_call"] is False
    assert response.metadata["reason"] == "credentials_absent"


def test_cross_region_profile_fails_closed_before_transport() -> None:
    transport = RecordingTransport(
        responses=[{"output": {"message": {"content": [{"text": "no"}]}}}]
    )
    cfg = _config(
        aws={
            "enabled": True,
            "allow_network": False,
            "region": "us-west-2",
            "cross_region_reviewed": False,
        }
    )
    cfg["aws"]["bedrock"]["model_id"] = "us.example-model"
    provider = BedrockConverseProvider(config=cfg, transport=transport, env={})
    response = provider.complete({"question": "hello"})
    assert response.metadata["reason"] == "cross_region_not_reviewed"
    assert transport.calls == []


def test_injected_converse_redacts_and_records_tokens() -> None:
    transport = RecordingTransport(
        responses=[
            {
                "output": {
                    "message": {
                        "role": "assistant",
                        "content": [{"text": "synthetic answer"}],
                    }
                },
                "usage": {"inputTokens": 3, "outputTokens": 2},
                "stopReason": "end_turn",
            }
        ]
    )
    cfg = _config(aws={"enabled": True, "region": "us-west-2"})
    cfg["aws"]["bedrock"]["model_id"] = "example-model"
    provider = BedrockConverseProvider(config=cfg, transport=transport, env={})
    response = provider.complete(
        {
            "question": "contact canary@example.invalid about CANARY-9",
            "prompt_version": "rag_answer.v1.0.0",
            "trace_id": "trace-1",
            "citations": ["catalog.metric.oee.v1"],
        }
    )
    assert response.metadata["aws_call"] is False
    assert response.metadata["transport"] == "injected"
    assert response.input_tokens == 3
    assert response.output_tokens == 2
    assert response.citations == ["catalog.metric.oee.v1"]
    blob = json.dumps(transport.calls)
    assert "canary@example.invalid" not in blob
    assert "CANARY-9" not in blob
    assert "[REDACTED_EMAIL]" in blob
    assert transport.calls[0]["operation"] == "converse"
    assert transport.calls[0]["payload"]["modelId"] == "example-model"


def test_forbidden_tool_never_reaches_transport() -> None:
    transport = RecordingTransport(responses=[{}])
    cfg = _config(aws={"enabled": True, "region": "us-west-2"})
    cfg["aws"]["bedrock"]["model_id"] = "example-model"
    provider = BedrockConverseProvider(config=cfg, transport=transport, env={})
    response = provider.complete(
        {
            "question": "run it",
            "tools": [{"name": "shell", "inputSchema": {"type": "object"}}],
        }
    )
    assert response.metadata["reason"] == "tool_not_allowlisted"
    assert transport.calls == []


def test_guardrail_does_not_authorize_tools_and_drops_assessments() -> None:
    transport = RecordingTransport(
        responses=[
            {
                "action": "NONE",
                "assessments": [{"sensitive": "CANARY-1"}],
            },
            {
                "output": {
                    "message": {
                        "content": [
                            {"text": "ok"},
                            {
                                "toolUse": {
                                    "name": "publish_ticket",
                                    "input": {"secret": "CANARY-2"},
                                }
                            },
                        ]
                    }
                },
                "usage": {},
            },
        ]
    )
    cfg = _config(aws={"enabled": True, "region": "us-west-2"})
    cfg["aws"]["bedrock"]["model_id"] = "example-model"
    cfg["aws"]["bedrock"]["guardrail_id"] = "gr-test"
    cfg["aws"]["bedrock"]["guardrail_version"] = "1"
    cfg["aws"]["bedrock"]["guardrail_compatibility_checked"] = True
    provider = BedrockConverseProvider(config=cfg, transport=transport, env={})
    response = provider.complete({"question": "status"})
    assert response.metadata["tool_execution"] == "refused_inside_provider"
    assert "not in the read-only registry" in response.text
    assert response.metadata["pending_tool_requests"] == [{"name": "publish_ticket"}]
    blob = json.dumps(response.metadata)
    assert "CANARY-2" not in blob
    assert response.metadata["assessments_retained"] is False
    assert transport.calls[0]["operation"] == "apply_guardrail"
    assert "CANARY" not in json.dumps(transport.calls)


def test_unverified_guardrail_fails_closed() -> None:
    transport = RecordingTransport(responses=[{}])
    cfg = _config(aws={"enabled": True, "region": "us-west-2"})
    cfg["aws"]["bedrock"]["model_id"] = "example-model"
    cfg["aws"]["bedrock"]["guardrail_id"] = "gr-test"
    cfg["aws"]["bedrock"]["guardrail_compatibility_checked"] = False
    provider = BedrockConverseProvider(config=cfg, transport=transport, env={})
    response = provider.complete({"question": "status"})
    assert response.metadata["reason"] == "guardrail_compatibility_unverified"
    assert transport.calls == []


def test_embedding_offline_uses_fake_provider() -> None:
    provider = BedrockEmbeddingProvider(config=load_config(), env={})
    vectors = provider.embed(["oee"])
    assert len(vectors) == 1
    assert len(vectors[0]) == 16
    assert provider.last_metadata["aws_call"] is False
    assert provider.last_metadata["reason"] == "aws_disabled"


def test_embedding_live_request_without_credentials_raises() -> None:
    cfg = _config(aws={"enabled": True, "allow_network": True, "region": "us-west-2"})
    cfg["aws"]["bedrock"]["embedding_model_id"] = "example-embed"
    provider = BedrockEmbeddingProvider(config=cfg, env={})
    with pytest.raises(AdapterClosedError) as caught:
        provider.embed(["oee"])
    assert caught.value.reason == "credentials_absent"
    assert provider.last_metadata["aws_call"] is False


def test_injected_embedding_uses_configured_body_field() -> None:
    transport = RecordingTransport(responses=[{"embedding": [0.1, 0.2]}])
    cfg = _config(aws={"enabled": True, "region": "us-west-2"})
    cfg["aws"]["bedrock"]["embedding_model_id"] = "example-embed"
    provider = BedrockEmbeddingProvider(config=cfg, transport=transport, env={})
    vectors = provider.embed(["CANARY-3"])
    assert vectors == [[0.1, 0.2]]
    assert provider.last_metadata["aws_call"] is False
    assert transport.calls[0]["payload"]["body"]["inputText"] != "CANARY-3"
    assert transport.calls[0]["payload"]["modelId"] == "example-embed"
