"""OpenSearch adapter: local kNN simulation, read-only, no live data-plane call."""

import pytest

from fulfilliq.adapters.gate import AdapterClosedError, RecordingTransport
from fulfilliq.ai.retrieval.corpus import Chunk
from fulfilliq.ai.retrieval.opensearch_adapter import OpenSearchVectorAdapter, build_knn_body
from fulfilliq.ai.retrieval.pgvector import build_pgvector_select
from fulfilliq.ai.sql_guard.policy import SqlPolicy
from fulfilliq.config import load_config


def _chunk(chunk_id: str, scope: str, text: str) -> Chunk:
    return Chunk(
        document_id=chunk_id,
        chunk_id=chunk_id,
        source_type="catalog",
        facility_scope=scope,
        classification="internal_synthetic",
        version="v1",
        content_hash="abc",
        text=text,
    )


def test_local_simulation_filters_facility_and_refuses_writes() -> None:
    chunks = [
        _chunk("sea", "FAC-SEA-01", "line oee availability performance quality"),
        _chunk("other", "FAC-OTHER", "unrelated packing note"),
        _chunk("global", "all", "shared metric definition oee"),
    ]
    adapter = OpenSearchVectorAdapter(chunks, config=load_config(), env={})
    hits = adapter.search("oee", actor_scope="FAC-SEA-01", k=5)
    ids = [hit.chunk_id for hit in hits]
    assert "other" not in ids
    assert "sea" in ids
    assert adapter.last_metadata["aws_call"] is False
    assert adapter.last_metadata["simulated"] is True
    with pytest.raises(AdapterClosedError):
        adapter.index(chunks)
    with pytest.raises(AdapterClosedError):
        adapter.delete("sea")
    with pytest.raises(AdapterClosedError):
        adapter.bulk([])


def test_injected_search_builds_knn_filter_and_reapplies_scope() -> None:
    chunks = [_chunk("sea", "FAC-SEA-01", "oee")]
    transport = RecordingTransport(
        responses=[
            {
                "hits": {
                    "hits": [
                        {
                            "_id": "allowed",
                            "_score": 1.0,
                            "_source": {
                                "chunk_id": "allowed",
                                "document_id": "allowed",
                                "text": "in scope",
                                "facility_scope": "FAC-SEA-01",
                                "source_type": "catalog",
                                "classification": "internal_synthetic",
                                "version": "v1",
                                "content_hash": "h",
                            },
                        },
                        {
                            "_id": "blocked",
                            "_score": 0.9,
                            "_source": {
                                "chunk_id": "blocked",
                                "document_id": "blocked",
                                "text": "other site",
                                "facility_scope": "FAC-OTHER",
                                "source_type": "catalog",
                                "classification": "internal_synthetic",
                                "version": "v1",
                                "content_hash": "h2",
                            },
                        },
                    ]
                }
            }
        ]
    )
    cfg = load_config()
    cfg = dict(cfg)
    aws = dict(cfg["aws"])
    aws["enabled"] = True
    aws["region"] = "us-west-2"
    cfg["aws"] = aws
    adapter = OpenSearchVectorAdapter(chunks, config=cfg, transport=transport, env={})
    hits = adapter.search("oee", actor_scope="FAC-SEA-01", k=2)
    assert [hit.chunk_id for hit in hits] == ["allowed"]
    assert adapter.last_metadata["aws_call"] is False
    body = transport.calls[0]["payload"]["body"]
    assert body["query"]["knn"]["embedding"]["filter"]["bool"]["minimum_should_match"] == 1
    assert transport.calls[0]["operation"] == "search"
    assert transport.calls[0]["payload"]["method"] == "POST"


def test_live_gate_does_not_call_unbundled_data_plane() -> None:
    cfg = dict(load_config())
    aws = dict(cfg["aws"])
    aws["enabled"] = True
    aws["allow_network"] = True
    aws["region"] = "us-west-2"
    env = {"AWS_ACCESS_KEY_ID": "ASIAEXAMPLE", "AWS_SECRET_ACCESS_KEY": "x"}
    cfg["aws"] = aws
    adapter = OpenSearchVectorAdapter([], config=cfg, env=env)
    with pytest.raises(AdapterClosedError) as caught:
        adapter.search("oee")
    assert caught.value.reason == "opensearch_data_plane_client_not_bundled"
    assert adapter.last_metadata["aws_call"] is False


def test_knn_body_and_pgvector_select_stay_read_only() -> None:
    body = build_knn_body([0.1, 0.2], 3, "all")
    assert "delete" not in body["query"]
    sql = build_pgvector_select(
        table="analytics.v_corpus_chunk",
        vector=[0.1, -0.2],
        k=3,
        facility_scope="FAC-SEA-01",
    )
    assert sql.lower().startswith("select ")
    assert "insert" not in sql.lower()
    policy = SqlPolicy(load_config())
    decision = policy.validate_sql_text(sql)
    assert decision.decision.value == "reject"
    with pytest.raises(ValueError):
        build_pgvector_select(table="public.secret", vector=[0.1], k=1, facility_scope="all")
