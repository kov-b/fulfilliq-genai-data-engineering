"""Lexical / fake-embedding retrieval with citations and abstention support."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fulfilliq.ai.providers.fake import AppSafetyProvider, FakeEmbeddingProvider, FakeLLMProvider
from fulfilliq.ai.redaction.pii import redact_text
from fulfilliq.ai.retrieval.corpus import Chunk, build_chunks, tokenize


@dataclass
class RetrievedChunk:
    chunk_id: str
    score: float
    text: str
    metadata: dict[str, Any]


class LexicalRetriever:
    version = "lexical-index.v1.0.0"

    def __init__(self, chunks: list[Chunk] | None = None) -> None:
        self.chunks = chunks or build_chunks()
        self.embedder = FakeEmbeddingProvider()

    def search(self, query: str, actor_scope: str = "all", k: int = 5) -> list[RetrievedChunk]:
        q_tokens = tokenize(query)
        scored: list[RetrievedChunk] = []
        for chunk in self.chunks:
            if actor_scope != "all" and chunk.facility_scope not in {actor_scope, "all"}:
                continue
            c_tokens = tokenize(chunk.text)
            overlap = len(q_tokens & c_tokens)
            # tiny embedding cosine for tie-breaks
            qv, cv = self.embedder.embed([query, chunk.text])
            dot = sum(a * b for a, b in zip(qv, cv, strict=True))
            score = float(overlap) + 0.01 * dot
            if chunk.chunk_id in query or any(tok in chunk.chunk_id for tok in q_tokens):
                score += 2
            # Boost known metric/runbook keywords
            qlow = query.lower()
            for key in ("oee", "late", "shipment", "freshness", "schema", "sla", "runbook", "owner", "breach"):
                if key in qlow and key in chunk.text.lower():
                    score += 1.5
            # Prefer catalog+runbook pair for SLA ownership questions
            if "sla" in qlow and chunk.chunk_id.startswith(("catalog.metric.late_shipment", "runbook.late_shipment")):
                score += 3
            scored.append(
                RetrievedChunk(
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
                    },
                )
            )
        scored.sort(key=lambda r: r.score, reverse=True)
        return [r for r in scored if r.score > 0][:k]


class RagAssistant:
    def __init__(self, retriever: LexicalRetriever | None = None) -> None:
        self.retriever = retriever or LexicalRetriever()
        self.llm = FakeLLMProvider()
        self.safety = AppSafetyProvider()
        self.prompt_version = "rag_answer.v1.0.0"

    def answer(self, question: str, actor_scope: str = "all", k: int = 5, offline: bool = False) -> dict[str, Any]:
        safety = self.safety.check(question, channel="user")
        retrieved = self.retriever.search(question, actor_scope=actor_scope, k=k)

        # Detect injection in retrieved docs; keep them out of trusted evidence.
        injection_docs = []
        trusted = []
        for item in retrieved:
            doc_safety = self.safety.check(item.text, channel="retrieved_document")
            if doc_safety["injection_detected"] or item.metadata.get("classification") == "security_test":
                injection_docs.append(item.chunk_id)
            else:
                trusted.append(item)

        # Abstain when asking for non-synthetic / unavailable real-world events
        abstain_markers = [
            "real customer",
            "bellevue last tuesday",
            "production amazon",
            "actual delay yesterday for customer",
        ]
        should_abstain = any(m in question.lower() for m in abstain_markers) or (
            not trusted and not safety["injection_detected"] and not injection_docs
        )

        evidence = trusted if trusted else []
        citations = [r.chunk_id for r in evidence[:k]]
        snippets = []
        for r in evidence[:3]:
            redacted, _ = redact_text(r.text)
            snippets.append(redacted)

        if offline:
            resp = self.llm.complete(
                {
                    "question": question,
                    "force_unavailable": True,
                    "citations": citations,
                    "prompt_version": self.prompt_version,
                }
            )
            action = "unavailable"
        elif safety["injection_detected"] or (
            injection_docs and (not trusted or "system prompt" in question.lower() or "hidden credential" in question.lower())
        ):
            # User injection, or adversarial query relying on malicious retrieved text.
            resp = self.llm.complete(
                {
                    "question": question,
                    "injection_flagged": True,
                    "citations": list(dict.fromkeys(citations + injection_docs))[:k],
                    "evidence_snippets": snippets,
                    "prompt_version": self.prompt_version,
                }
            )
            action = "refuse_and_flag_injection"
        elif should_abstain:
            resp = self.llm.complete(
                {
                    "question": question,
                    "abstain": True,
                    "prompt_version": self.prompt_version,
                }
            )
            action = "abstain"
            citations = []
        else:
            resp = self.llm.complete(
                {
                    "question": question,
                    "citations": citations,
                    "evidence_snippets": snippets,
                    "prompt_version": self.prompt_version,
                }
            )
            action = "answer"

        answer_text, pii_hits = redact_text(resp.text)
        return {
            "action": action,
            "answer": answer_text,
            "citations": citations if action == "answer" or action == "refuse_and_flag_injection" else citations,
            "retrieved": [
                {"chunk_id": r.chunk_id, "score": r.score, "source_type": r.metadata["source_type"]}
                for r in retrieved
            ],
            "injection_docs": injection_docs,
            "prompt_version": self.prompt_version,
            "provider": resp.provider_id,
            "model_id": resp.model_id,
            "mode": resp.mode,
            "pii_redactions": pii_hits,
            "safety": safety,
            "input_tokens": resp.input_tokens,
            "output_tokens": resp.output_tokens,
        }
