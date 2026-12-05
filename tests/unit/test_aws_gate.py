"""Offline tests for the AWS fail-closed gate. No network and no SDK."""

from fulfilliq.adapters.boto3_transport import Boto3Transport
from fulfilliq.adapters.gate import (
    AdapterClosedError,
    credentials_present,
    cross_region_requested,
    decide_gate,
)
from fulfilliq.config import load_config


def test_default_config_keeps_network_closed() -> None:
    aws = load_config()["aws"]
    assert aws["enabled"] is False
    assert aws["allow_network"] is False
    assert aws["region"] is None
    assert aws["cross_region_reviewed"] is False


def test_disabled_ignores_ambient_credential_names(monkeypatch) -> None:
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "ASIAEXAMPLE")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "not-a-real-secret")
    decision = decide_gate(enabled=False, allow_network=True, region="us-east-1")
    assert decision.reason == "aws_disabled"
    assert decision.live is False
    assert decision.ready is False


def test_enabled_without_credentials_fails_closed() -> None:
    decision = decide_gate(
        enabled=True,
        allow_network=True,
        region="us-east-1",
        env={},
    )
    assert decision.reason == "credentials_absent"
    assert decision.live is False


def test_enabled_without_explicit_network_fails_closed() -> None:
    decision = decide_gate(
        enabled=True,
        allow_network=False,
        region="us-east-1",
        env={"AWS_ACCESS_KEY_ID": "ASIAEXAMPLE", "AWS_SECRET_ACCESS_KEY": "x"},
    )
    assert decision.reason == "network_not_explicitly_enabled"
    assert decision.live is False


def test_missing_region_fails_closed() -> None:
    decision = decide_gate(enabled=True, allow_network=True, region=None, env={})
    assert decision.reason == "missing_region"


def test_cross_region_profile_requires_review() -> None:
    assert cross_region_requested("us.example-model", None, False) is True
    assert cross_region_requested("example-model", None, False) is False
    decision = decide_gate(
        enabled=True,
        allow_network=False,
        region="us-west-2",
        env={},
        transport_injected=True,
        cross_region=True,
        cross_region_reviewed=False,
    )
    assert decision.reason == "cross_region_not_reviewed"
    assert decision.ready is False


def test_injected_transport_is_not_a_live_call() -> None:
    decision = decide_gate(
        enabled=True,
        allow_network=False,
        region="us-west-2",
        env={},
        transport_injected=True,
    )
    assert decision.ready is True
    assert decision.live is False
    assert decision.reason == "injected_transport"


def test_live_gate_opens_only_with_credential_signal() -> None:
    env = {"AWS_ACCESS_KEY_ID": "ASIAEXAMPLE", "AWS_SECRET_ACCESS_KEY": "x"}
    decision = decide_gate(enabled=True, allow_network=True, region="us-west-2", env=env)
    assert decision.live is True
    assert decision.reason == "live_gate_open"
    assert credentials_present({}) is False
    assert credentials_present({"AWS_PROFILE": "sandbox"}) is True


def test_boto3_transport_fails_closed_when_sdk_missing(monkeypatch) -> None:
    import builtins

    real_import = builtins.__import__

    def _blocked(name, globals=None, locals=None, fromlist=(), level=0):  # noqa: A002
        if name == "boto3":
            raise ImportError("boto3 missing")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", _blocked)
    try:
        Boto3Transport("us-west-2")
    except AdapterClosedError as exc:
        assert exc.reason == "boto3_unavailable"
    else:
        raise AssertionError("expected boto3_unavailable")
