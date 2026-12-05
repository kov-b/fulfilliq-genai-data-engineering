"""Optional OpenSearch vector retrieval.

Application code owns metadata filters and citation fields. The offline path
is an in-memory kNN index over the synthetic corpus using the fake embedder.
It is labeled simulated and does not call AWS. Index and delete operations
are refused. The live data-plane client is not bundled, so an open network
gate still fails closed instead of sending a signed request.
"""

from __future__ import annotations

import math
from typing import Any

from fulfilliq.adapters.gate import AdapterClosedError, decide_gate
from fulfilliq.ai.providers.fake import FakeEmbeddingProvider
from fulfilliq.ai.retrieval.corpus import Chunk, build_chunks
from fulfilliq.ai.retrieval.retriever import RetrievedChunk


def build_knn_body(
    vector: list[float],
    k: int,
    facility_scope: str,
    *,
    vector_field: str = "embedding",
) -> dict[str, Any]:
    if facility_scope == "all":
        scope_filter: dict[str, Any] = {"match_all": {}}
    else:
        scope_filter = {
            "bool": {
                "should": [
                    {"term": {"facility_scope": facility_scope}},
                    {"term": {"facility_scope": "all"}},
                ],
                "minimum_should_match": 1,
            }
        }
    return {
        "size": k,
        "_source": [
            "chunk_id",
            "document_id",
            "text",
            "source_type",
            "facility_scope",
            "classification",
            "version",
            "content_hash",
        ],
        "query": {"knn": {vector_field: {"vector": vector, "k": k, "filter": scope_filter}}},
    }


def _cosine(left: list[float], right: list[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(a * a for a in left)) or 1.0
    right_norm = math.sqrt(sum(b * b for b in right)) or 1.0
    return dot / (left_norm * right_norm)


class OpenSearchVectorAdapter:
    def __init__(
        self,
        chunks: list[Chunk] | None = None,
        *,
        config: dict[str, Any] | None = None,
        transport: Any | None = None,
        env: dict[str, str] | None = None,
        embedder: FakeEmbeddingProvider | None = None,
    ) -> None:
        aws = (config or {}).get("aws") or {}
        search = aws.get("opensearch") or {}
        self.chunks = chunks if chunks is not None else build_chunks()
        self.embedder = embedder or FakeEmbeddingProvider()
        self.region = aws.get("region")
        self.enabled = bool(aws.get("enabled", False))
        self.allow_network = bool(aws.get("allow_network", False))
        self.endpoint = search.get("endpoint")
        self.index_name = search.get("index_name") or "fulfilliq-chunks"
        self.vector_field = search.get("vector_field") or "embedding"
        self.allow_local_simulation = bool(search.get("allow_local_simulation", True))
        self.transport = transport
        self.env = env
        self._vectors = self.embedder.embed([chunk.text for chunk in self.chunks])
        self.last_metadata: dict[str, Any] = {"aws_call": False, "mode": "offline"}

    def index(self, *_args: Any, **_kwargs: Any) -> None:
        raise AdapterClosedError("index_write_refused")

    def delete(self, *_args: Any, **_kwargs: Any) -> None:
        raise AdapterClosedError("delete_write_refused")

    def bulk(self, *_args: Any, **_kwargs: Any) -> None:
        raise AdapterClosedError("bulk_write_refused")

    def search(self, query: str, actor_scope: str = "all", k: int = 5) -> list[RetrievedChunk]:
        gate = decide_gate(
            enabled=self.enabled,
            allow_network=self.allow_network,
            region=self.region,
            env=self.env,
            transport_injected=self.transport is not None,
        )
        if self.transport is not None and gate.ready:
            return self._remote_search(query, actor_scope, k, live=False)
        if gate.live:
            self.last_metadata = {
                "aws_call": False,
                "mode": "offline",
                "reason": "opensearch_data_plane_client_not_bundled",
            }
            raise AdapterClosedError("opensearch_data_plane_client_not_bundled")
        if self.enabled and not gate.ready:
            self.last_metadata = {"aws_call": False, "mode": "offline", "reason": gate.reason}
            raise AdapterClosedError(gate.reason)
        if not self.allow_local_simulation:
            self.last_metadata = {
                "aws_call": False,
                "mode": "offline",
                "reason": "local_simulation_disabled",
            }
            return []
        return self._local_search(query, actor_scope, k)

    def _local_search(self, query: str, actor_scope: str, k: int) -> list[RetrievedChunk]:
        query_vector = self.embedder.embed([query])[0]
        scored: list[RetrievedChunk] = []
        for chunk, vector in zip(self.chunks, self._vectors, strict=True):
            if not _scope_allows(chunk.facility_scope, actor_scope):
                continue
            scored.append(_chunk(chunk, _cosine(query_vector, vector), "in-memory-simulated"))
        scored.sort(key=lambda item: item.score, reverse=True)
        self.last_metadata = {
            "aws_call": False,
            "mode": "offline",
            "simulated": True,
            "reason": "in_memory_knn",
            "index": "in-memory-simulated",
        }
        return scored[:k]

    def _remote_search(
        self,
        query: str,
        actor_scope: str,
        k: int,
        *,
        live: bool,
    ) -> list[RetrievedChunk]:
        vector = self.embedder.embed([query])[0]
        body = build_knn_body(vector, k, actor_scope, vector_field=self.vector_field)
        payload = {
            "method": "POST",
            "path": f"/{self.index_name}/_search",
            "index": self.index_name,
            "endpoint": self.endpoint,
            "body": body,
        }
        transport = self.transport
        if transport is None:
            raise AdapterClosedError("transport_missing")
        raw = transport.invoke("opensearch", "search", payload)
        hits = ((raw.get("hits") or {}).get("hits")) or []
        retrieved: list[RetrievedChunk] = []
        for hit in hits:
            source = hit.get("_source") or {}
            chunk = Chunk(
                document_id=str(source.get("document_id") or ""),
                chunk_id=str(source.get("chunk_id") or hit.get("_id") or ""),
                source_type=str(source.get("source_type") or "catalog"),
                facility_scope=str(source.get("facility_scope") or "all"),
                classification=str(source.get("classification") or "internal_synthetic"),
                version=str(source.get("version") or "v1"),
                content_hash=str(source.get("content_hash") or ""),
                text=str(source.get("text") or ""),
            )
            if not _scope_allows(chunk.facility_scope, actor_scope):
                continue
            retrieved.append(_chunk(chunk, float(hit.get("_score") or 0.0), self.index_name))
        self.last_metadata = {
            "aws_call": live,
            "mode": "aws-integration" if live else "offline",
            "simulated": not live,
            "transport": "injected",
            "reason": "search_ok",
        }
        return retrieved[:k]


def _scope_allows(chunk_scope: str, actor_scope: str) -> bool:
    if actor_scope == "all":
        return True
    return chunk_scope in {actor_scope, "all"}


def _chunk(chunk: Chunk, score: float, index_name: str) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk.chunk_id,
        score=score,
        text=chunk.text,
        metadata={
            "document_id": chunk.document_id,
            "source_type": chunk.source_type,
            "facility_scope": chunk.facility_scope,
            "classification": chunk.classification,
            "version": chunk.version,
            "content_hash": chunk.content_hash,
            "index": index_name,
        },
    )
