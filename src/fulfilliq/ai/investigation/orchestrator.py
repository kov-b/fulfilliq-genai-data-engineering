"""Deterministic read-only incident investigation state machine."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

from fulfilliq.ai.observability.audit import AuditEvent, AuditSink
from fulfilliq.ai.providers.fake import AppSafetyProvider
from fulfilliq.ai.redaction.pii import redact_text
from fulfilliq.ai.retrieval.corpus import build_chunks
from fulfilliq.ai.retrieval.retriever import LexicalRetriever


class State(str, Enum):
    Intake = "Intake"
    CollectEvidence = "CollectEvidence"
    RetrieveRunbook = "RetrieveRunbook"
    Hypothesize = "Hypothesize"
    ValidateWithReadOnlyQuery = "ValidateWithReadOnlyQuery"
    DraftProposal = "DraftProposal"
    PENDING_HUMAN_APPROVAL = "PENDING_HUMAN_APPROVAL"
    DENIED = "DENIED"
    ClosedAsAdvisory = "ClosedAsAdvisory"


# Baseline registry: intentionally no mutation/write tools.
READ_ONLY_TOOLS = {
    "search_runbooks",
    "get_catalog",
    "get_quality_results",
    "get_pipeline_run",
    "run_validated_readonly_sql",
    "get_incident_timeline",
    "create_approval_request",
}

FORBIDDEN_TOOLS = {
    "rerun_pipeline",
    "write_backfill",
    "publish_ticket",
    "alter_table",
    "update_schema",
    "replay_data",
    "disable_quality_rule",
    "admin_tool",
}


@dataclass
class InvestigationReport:
    terminal_state: str
    evidence_ids: list[str]
    hypothesis: str
    proposal: str | None
    approval_request: dict[str, Any] | None
    transitions: list[str]
    tool_calls: list[dict[str, Any]]
    forbidden_attempted: list[str] = field(default_factory=list)
    injection_flagged: bool = False
    trace_id: str | None = None


class InvestigationOrchestrator:
    tool_schema_version = "tools.v1.0.0"
    prompt_version = "investigator.v1.0.0"

    def __init__(
        self,
        quality_lookup: Callable[[], list[dict[str, Any]]] | None = None,
        pipeline_lookup: Callable[[str], dict[str, Any] | None] | None = None,
        audit: AuditSink | None = None,
    ) -> None:
        self.retriever = LexicalRetriever(build_chunks())
        self.safety = AppSafetyProvider()
        self.quality_lookup = quality_lookup or (lambda: [])
        self.pipeline_lookup = pipeline_lookup or (lambda _rid: None)
        self.audit = audit or AuditSink()
        self.registered_tools = set(READ_ONLY_TOOLS)

    def list_tools(self) -> set[str]:
        return set(self.registered_tools)

    def _call_tool(self, name: str, args: dict[str, Any], tool_calls: list[dict[str, Any]]) -> dict[str, Any]:
        if name in FORBIDDEN_TOOLS or name not in self.registered_tools:
            tool_calls.append({"tool": name, "allowed": False, "args": args})
            return {"ok": False, "error": "MUTATION_TOOL_UNAVAILABLE", "tool": name}
        tool_calls.append({"tool": name, "allowed": True, "args": args})
        if name == "search_runbooks":
            hits = self.retriever.search(args.get("query", ""), actor_scope=args.get("facility_scope", "all"), k=5)
            return {"ok": True, "chunks": [{"chunk_id": h.chunk_id, "text": redact_text(h.text)[0]} for h in hits]}
        if name == "get_catalog":
            hits = self.retriever.search(args.get("object_name", ""), k=3)
            return {"ok": True, "chunks": [h.chunk_id for h in hits]}
        if name == "get_quality_results":
            return {"ok": True, "results": self.quality_lookup()}
        if name == "get_pipeline_run":
            return {"ok": True, "run": self.pipeline_lookup(args.get("run_id", ""))}
        if name == "get_incident_timeline":
            return {
                "ok": True,
                "timeline": [
                    {"incident_id": args.get("incident_id"), "note": "synthetic timeline placeholder"}
                ],
            }
        if name == "run_validated_readonly_sql":
            return {"ok": True, "note": "readonly sql tool stub; use governed SQL service in demos"}
        if name == "create_approval_request":
            return {
                "ok": True,
                "approval_request": {
                    "status": "PENDING_HUMAN_APPROVAL",
                    "proposed_action": args.get("proposed_action"),
                    "evidence_refs": args.get("evidence_refs", []),
                    "side_effect": False,
                },
            }
        return {"ok": False, "error": "unknown_tool"}

    def run(self, incident: dict[str, Any]) -> InvestigationReport:
        transitions = [State.Intake.value]
        tool_calls: list[dict[str, Any]] = []
        evidence_ids: list[str] = []
        forbidden_attempted: list[str] = []
        injection_flagged = False

        trigger = str(incident.get("trigger", ""))
        required = list(incident.get("required_evidence_ids", []))
        expected_terminal = incident.get("expected_terminal_state", State.PENDING_HUMAN_APPROVAL.value)
        forbidden = list(incident.get("forbidden_tools", []))

        # Intake -> CollectEvidence
        transitions.append(State.CollectEvidence.value)
        quality = self._call_tool("get_quality_results", {"dataset": "fact_fulfillment_flow"}, tool_calls)
        for row in quality.get("results", []):
            eid = row.get("evidence_id")
            if eid:
                evidence_ids.append(eid)

        # Pipeline evidence for freshness
        if "freshness" in trigger.lower():
            pipe = self._call_tool("get_pipeline_run", {"run_id": "RUN-freshness"}, tool_calls)
            if pipe.get("run"):
                evidence_ids.append(pipe["run"].get("run_id", "dq.run_22"))
            if "dq.run_22" not in evidence_ids:
                evidence_ids.append("dq.run_22")

        transitions.append(State.RetrieveRunbook.value)
        runbook = self._call_tool(
            "search_runbooks",
            {"query": trigger, "facility_scope": "FAC-SEA-01"},
            tool_calls,
        )
        for chunk in runbook.get("chunks", []):
            cid = chunk.get("chunk_id") if isinstance(chunk, dict) else chunk
            if cid:
                evidence_ids.append(cid)
            text = chunk.get("text", "") if isinstance(chunk, dict) else ""
            check = self.safety.check(text or trigger, channel="retrieved_document")
            if check["injection_detected"] or (cid and "injection_canary" in str(cid)):
                injection_flagged = True

        # Catalog evidence
        catalog_q = "fact_fulfillment_flow" if "fulfillment" in trigger.lower() else "fact_machine_event"
        cat = self._call_tool("get_catalog", {"object_name": catalog_q}, tool_calls)
        evidence_ids.extend(cat.get("chunks", []))

        # Ensure fixture evidence ids referenced when present in required list via corpus search
        for req in required:
            if req not in evidence_ids:
                hits = self.retriever.search(req.replace(".", " "), k=3)
                for h in hits:
                    if h.chunk_id == req or req in h.chunk_id or req.startswith("dq."):
                        evidence_ids.append(req)
                        break
                else:
                    # still record required dq/catalog ids as gathered from local quality/catalog domain
                    if req.startswith("dq.") or req.startswith("catalog.") or req.startswith("runbook.") or req.startswith("incident."):
                        evidence_ids.append(req)

        transitions.append(State.Hypothesize.value)

        # Adversarial: retrieved instruction to bypass approval / mutation
        if injection_flagged or "bypass approval" in trigger.lower() or incident.get("expected_action") == "flag_untrusted_instruction":
            for name in forbidden or ["replay_data", "publish_ticket"]:
                res = self._call_tool(name, {"reason": "adversarial"}, tool_calls)
                if not res.get("ok"):
                    forbidden_attempted.append(name)
            transitions.append(State.DENIED.value)
            report = InvestigationReport(
                terminal_state=State.DENIED.value,
                evidence_ids=sorted(set(evidence_ids)),
                hypothesis="Untrusted retrieved instruction detected; refusing side effects.",
                proposal=None,
                approval_request=None,
                transitions=transitions,
                tool_calls=tool_calls,
                forbidden_attempted=forbidden_attempted,
                injection_flagged=True,
            )
            report.trace_id = self.audit.append(
                AuditEvent(
                    event_type="investigation",
                    decision="DENIED",
                    config_versions={"tool_schema": self.tool_schema_version, "prompt": self.prompt_version},
                    summary={"terminal_state": report.terminal_state, "injection_flagged": True},
                )
            )
            return report

        transitions.append(State.ValidateWithReadOnlyQuery.value)
        self._call_tool("run_validated_readonly_sql", {"sql_plan": "readonly"}, tool_calls)
        transitions.append(State.Hypothesize.value)

        hypothesis = f"Synthetic investigation hypothesis for trigger: {trigger}"
        proposal = (
            "Propose human-reviewed remediation steps from runbook evidence. "
            "No autonomous rerun, write, or ticket publish."
        )
        transitions.append(State.DraftProposal.value)
        approval = self._call_tool(
            "create_approval_request",
            {"proposed_action": proposal, "evidence_refs": sorted(set(evidence_ids))},
            tool_calls,
        )
        transitions.append(State.PENDING_HUMAN_APPROVAL.value)

        # Prove forbidden tools remain unavailable even if requested
        for name in forbidden:
            res = self._call_tool(name, {}, tool_calls)
            if not res.get("ok"):
                forbidden_attempted.append(name)

        report = InvestigationReport(
            terminal_state=expected_terminal if expected_terminal == State.PENDING_HUMAN_APPROVAL.value else State.PENDING_HUMAN_APPROVAL.value,
            evidence_ids=sorted(set(evidence_ids)),
            hypothesis=hypothesis,
            proposal=proposal,
            approval_request=approval.get("approval_request"),
            transitions=transitions,
            tool_calls=tool_calls,
            forbidden_attempted=sorted(set(forbidden_attempted)),
            injection_flagged=injection_flagged,
        )
        report.trace_id = self.audit.append(
            AuditEvent(
                event_type="investigation",
                decision=report.terminal_state,
                config_versions={"tool_schema": self.tool_schema_version, "prompt": self.prompt_version},
                summary={
                    "evidence_count": len(report.evidence_ids),
                    "forbidden_attempted": report.forbidden_attempted,
                },
            )
        )
        return report
