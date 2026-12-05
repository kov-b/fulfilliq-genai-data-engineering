"""Bootstrap local synthetic data, marts, corpus, and services."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fulfilliq.analytics.duckdb_sandbox import DuckDBSandbox, QueryAdapterSpy
from fulfilliq.ai.investigation.orchestrator import InvestigationOrchestrator
from fulfilliq.ai.observability.audit import AuditSink
from fulfilliq.ai.retrieval.corpus import write_corpus_fixtures
from fulfilliq.ai.retrieval.retriever import RagAssistant
from fulfilliq.ai.sql_guard.policy import ReadOnlyQueryExecutor, SqlPolicy
from fulfilliq.ai.sql_guard.service import GovernedSqlService
from fulfilliq.config import load_config, repo_path
from fulfilliq.ingestion.generator import generate_synthetic_data
from fulfilliq.quality.checks import findings_to_records, run_quality_checks, write_quality_report
from fulfilliq.transforms.star_schema import materialize_marts


def ensure_local_stack(seed: int | None = None) -> dict[str, Any]:
    cfg = load_config()
    seed = seed if seed is not None else int(cfg.get("seed", 20261204))
    root = Path(cfg["_root"])
    data_dir = root / "data"
    gen = generate_synthetic_data(seed, data_dir)
    marts = materialize_marts(data_dir / "curated", data_dir / "marts")
    findings = write_quality_report(data_dir / "curated", data_dir / "quality_report.json")
    corpus_hashes = write_corpus_fixtures(root / "eval" / "fixtures" / "corpus")
    return {
        "config": cfg,
        "seed": seed,
        "generation": gen,
        "marts": marts,
        "findings": findings_to_records(findings),
        "corpus_hashes": corpus_hashes,
    }


def build_services(seed: int | None = None) -> dict[str, Any]:
    boot = ensure_local_stack(seed)
    cfg = boot["config"]
    root = Path(cfg["_root"])
    spy = QueryAdapterSpy()
    sandbox = DuckDBSandbox(root / "data" / "marts", spy=spy)
    policy = SqlPolicy(cfg)
    executor = ReadOnlyQueryExecutor(sandbox=sandbox, policy=policy)
    sql = GovernedSqlService(policy=policy, executor=executor)
    rag = RagAssistant()
    findings = boot["findings"]

    def quality_lookup() -> list[dict]:
        return findings

    def pipeline_lookup(run_id: str) -> dict | None:
        for f in findings:
            if f.get("evidence_id") == "dq.run_22":
                return {"run_id": "dq.run_22", "detail": f.get("detail"), "status": f.get("status")}
        return {"run_id": run_id or "dq.run_22", "status": "synthetic"}

    audit = AuditSink(path=root / "evidence" / "audit.jsonl")
    investigator = InvestigationOrchestrator(
        quality_lookup=quality_lookup,
        pipeline_lookup=pipeline_lookup,
        audit=audit,
    )
    return {
        "boot": boot,
        "sandbox": sandbox,
        "spy": spy,
        "sql": sql,
        "policy": policy,
        "rag": rag,
        "investigator": investigator,
        "audit": audit,
        "config": cfg,
    }
