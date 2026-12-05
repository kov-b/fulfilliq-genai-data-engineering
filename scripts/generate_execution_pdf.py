"""Generate the FulfillIQ V3 execution-guide PDF from the approved specification.

This script is a delivery helper. The Markdown source remains docs/EXECUTION_GUIDE.md.
"""

from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak,
    KeepTogether, Flowable,
)


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "FulfillIQ_V3_Execution_Guide.pdf"

NAVY = colors.HexColor("#0B1F3A")
BLUE = colors.HexColor("#1677B9")
TEAL = colors.HexColor("#0E7490")
GREEN = colors.HexColor("#12715B")
PALE_BLUE = colors.HexColor("#EAF4FB")
PALE_GREEN = colors.HexColor("#EAF7F1")
PALE_GRAY = colors.HexColor("#F3F5F7")
INK = colors.HexColor("#182230")
MUTED = colors.HexColor("#536273")
RED = colors.HexColor("#AA2E25")


class Rule(Flowable):
    def __init__(self, width=6.5 * inch, color=BLUE, height=2):
        super().__init__()
        self.width, self.height, self.color = width, height, color

    def draw(self):
        self.canv.setStrokeColor(self.color)
        self.canv.setLineWidth(self.height)
        self.canv.line(0, self.height / 2, self.width, self.height / 2)


class FlowBand(Flowable):
    """A compact architecture/trust-boundary diagram drawn as vector shapes."""
    def __init__(self):
        super().__init__()
        self.width = 6.5 * inch
        self.height = 2.12 * inch

    def draw_box(self, x, y, w, h, label, fill, text=INK):
        c = self.canv
        c.setFillColor(fill)
        c.setStrokeColor(colors.white)
        c.roundRect(x, y, w, h, 6, fill=1, stroke=1)
        c.setFillColor(text)
        c.setFont("Helvetica-Bold", 7.2)
        lines = label.split("\n")
        yy = y + h / 2 + (len(lines) - 1) * 4
        for line in lines:
            c.drawCentredString(x + w / 2, yy, line)
            yy -= 8

    def arrow(self, x1, y1, x2, y2, color=BLUE):
        c = self.canv
        c.setStrokeColor(color)
        c.setFillColor(color)
        c.setLineWidth(1.1)
        c.line(x1, y1, x2, y2)
        c.circle(x2, y2, 1.8, fill=1, stroke=0)

    def draw(self):
        c = self.canv
        self.draw_box(0, 93, 78, 28, "Synthetic events\n+quality + catalog", PALE_BLUE)
        self.draw_box(104, 93, 86, 28, "Spark / SQL\n+curated marts", PALE_BLUE)
        self.draw_box(219, 93, 94, 28, "Policy gateway\n+redaction + audit", colors.HexColor("#DFF2F7"))
        self.draw_box(342, 116, 95, 28, "Citation-first\n+RAG retrieval", PALE_GREEN)
        self.draw_box(342, 75, 95, 28, "SQL AST policy\n+read-only only", PALE_GREEN)
        self.draw_box(342, 34, 95, 28, "Investigation\n+approval stop", colors.HexColor("#FFF2E8"))
        self.draw_box(219, 4, 94, 25, "Redacted traces\n+evaluation evidence", PALE_GRAY)
        self.arrow(78, 107, 104, 107)
        self.arrow(190, 107, 219, 107)
        self.arrow(313, 107, 342, 130)
        self.arrow(313, 103, 342, 89)
        self.arrow(313, 99, 342, 48)
        self.arrow(266, 93, 266, 29, TEAL)
        c.setFillColor(MUTED)
        c.setFont("Helvetica", 7.1)
        c.drawString(0, 134, "Data plane")
        c.drawString(219, 151, "Control plane")
        c.setFillColor(RED)
        c.setFont("Helvetica-Bold", 7.0)
        c.drawRightString(self.width, 6, "No DDL/DML, side-effect tools, IAM changes, or autonomous remediation")


def make_styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="CoverTitle", parent=styles["Title"], fontName="Helvetica-Bold",
        fontSize=27, leading=31, textColor=NAVY, alignment=TA_LEFT, spaceAfter=12,
    ))
    styles.add(ParagraphStyle(
        name="CoverSub", parent=styles["BodyText"], fontName="Helvetica",
        fontSize=12.5, leading=18, textColor=MUTED, spaceAfter=18,
    ))
    styles.add(ParagraphStyle(
        name="H1x", parent=styles["Heading1"], fontName="Helvetica-Bold",
        fontSize=16, leading=20, textColor=NAVY, spaceBefore=3, spaceAfter=8,
        keepWithNext=True,
    ))
    styles.add(ParagraphStyle(
        name="H2x", parent=styles["Heading2"], fontName="Helvetica-Bold",
        fontSize=10.8, leading=14, textColor=TEAL, spaceBefore=9, spaceAfter=4,
        keepWithNext=True,
    ))
    styles.add(ParagraphStyle(
        name="Bodyx", parent=styles["BodyText"], fontName="Helvetica",
        fontSize=9.1, leading=13, textColor=INK, spaceAfter=5,
    ))
    styles.add(ParagraphStyle(
        name="Small", parent=styles["BodyText"], fontName="Helvetica",
        fontSize=7.6, leading=10, textColor=MUTED, spaceAfter=3,
    ))
    styles.add(ParagraphStyle(
        name="Bulletx", parent=styles["BodyText"], fontName="Helvetica",
        fontSize=8.9, leading=12.2, textColor=INK, leftIndent=12, firstLineIndent=-8,
        spaceAfter=2.8,
    ))
    styles.add(ParagraphStyle(
        name="Callout", parent=styles["BodyText"], fontName="Helvetica-Bold",
        fontSize=9.3, leading=13, textColor=NAVY, alignment=TA_LEFT,
    ))
    return styles


def p(text, style):
    return Paragraph(text, style)


def bullets(items, styles):
    return [p("• " + item, styles["Bulletx"]) for item in items]


def card(text, styles, color=PALE_BLUE):
    t = Table([[p(text, styles["Callout"])]], colWidths=[6.36 * inch])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), color),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#C8D7E5")),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return t


def phase_block(number, title, build, exit_gate, styles):
    title_row = p(f"<b>{number}. {title}</b>", styles["H2x"])
    build_row = p(f"<b>Build:</b> {build}", styles["Bodyx"])
    gate_row = p(f"<b>Exit gate:</b> {exit_gate}", styles["Bodyx"])
    return KeepTogether([title_row, build_row, gate_row, Spacer(1, 3)])


def footer(canvas, doc):
    canvas.saveState()
    page = canvas.getPageNumber()
    canvas.setStrokeColor(colors.HexColor("#D5DDE6"))
    canvas.line(doc.leftMargin, 0.52 * inch, letter[0] - doc.rightMargin, 0.52 * inch)
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(doc.leftMargin, 0.34 * inch, "FulfillIQ V3 - execution guide - synthetic portfolio specification")
    canvas.drawRightString(letter[0] - doc.rightMargin, 0.34 * inch, f"Page {page}")
    canvas.restoreState()


def build_pdf():
    styles = make_styles()
    doc = SimpleDocTemplate(
        str(OUT), pagesize=letter, leftMargin=0.58 * inch, rightMargin=0.58 * inch,
        topMargin=0.58 * inch, bottomMargin=0.72 * inch,
        title="FulfillIQ V3 Execution Guide", author="FulfillIQ portfolio specification",
    )
    story = []
    story += [Spacer(1, 0.35 * inch), p("FULFILLIQ V3", styles["Small"]), Rule(color=BLUE), Spacer(1, 0.22 * inch)]
    story += [p("Governed GenAI Data Engineering", styles["CoverTitle"])]
    story += [p("Execution guide for a synthetic fulfillment, warehouse-automation, and packaging analytics portfolio project.", styles["CoverSub"])]
    story += [card("<b>Outcome:</b> A reproducible local-first data platform with citation-first RAG, proposal-first read-only SQL, and human-approved incident investigation. It is a testable portfolio specification - not a production or business-impact claim.", styles, PALE_GREEN)]
    story += [Spacer(1, 0.3 * inch), p("What this build proves", styles["H2x"])]
    story += bullets([
        "Data-engineering depth: Python, SQL, Spark-compatible transformations, dimensional models, data quality, Redshift/Athena patterns, batch and real-time design.",
        "Responsible GenAI: versioned retrieval evidence, governed tool calls, prompt/model configuration, PII redaction, audit traces, and offline fallback.",
        "Evidence discipline: a score is reported only when a versioned benchmark bundle produces the numerator, denominator, configuration, and limitations.",
    ], styles)
    story += [Spacer(1, 0.18 * inch), p("Non-negotiable boundary", styles["H2x"]), card("No autonomous destructive action: no DDL/DML, deletes, IAM changes, infrastructure changes, arbitrary shell/AWS CLI access, backfills, ticket publishing, or use of real customer data. Any remediation is a human-reviewed proposal.", styles, colors.HexColor("#FFF0ED"))]
    story.append(PageBreak())

    story += [p("Reference architecture and trust boundary", styles["H1x"]), p("The project separates the analytics data plane from a policy-controlled GenAI control plane. The model plans and summarizes; typed gateways validate and execute only approved read-only behavior.", styles["Bodyx"]), Spacer(1, 5), FlowBand(), Spacer(1, 8)]
    data = [
        [p("Layer", styles["Small"]), p("Must-have", styles["Small"]), p("Safety/control", styles["Small"])],
        [p("Data", styles["Small"]), p("Synthetic Parquet, SQL/Python/Spark transforms, OEE/flow/quality/SLA marts", styles["Small"]), p("Contracts, dedup, freshness, drift, PII canaries", styles["Small"])],
        [p("Retrieval", styles["Small"]), p("Catalog, runbooks, quality rules, sanitized incidents; citations + abstention", styles["Small"]), p("Redact before index; metadata/access filters; retrieved text is untrusted", styles["Small"])],
        [p("SQL", styles["Small"]), p("Structured plan, AST validation, local DuckDB or optional Athena/Redshift adapter", styles["Small"]), p("Views/allowlist/limits/confirmation/read-only identity", styles["Small"])],
        [p("Agent", styles["Small"]), p("State machine gathers evidence and drafts proposal", styles["Small"]), p("Only read-only tools; stop at PENDING_HUMAN_APPROVAL", styles["Small"])]
    ]
    tbl = Table(data, colWidths=[0.72 * inch, 2.85 * inch, 2.79 * inch], repeatRows=1)
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, 1), (-1, -1), colors.white), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE_GRAY]),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#C9D2DC")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story += [tbl, Spacer(1, 10), card("<b>Optional cloud posture:</b> Use Amazon Bedrock Runtime Converse behind a provider interface; OpenSearch Serverless vectors or pgvector for retrieval; a restricted Athena workgroup or Redshift Data API with a dedicated read-only principal. Treat model/Region availability as configuration that must be checked, never as a permanent assumption.", styles)]
    story.append(PageBreak())

    story += [p("Phased build plan", styles["H1x"]), p("Progress only after the exit gate for the current phase is green. This ordering makes the GenAI layer core, bounded, and measurable rather than decorative.", styles["Bodyx"])]
    for entry in [
        ("0", "Contract and threat model", "Repository skeleton, synthetic-data statement, trust boundaries, data classification, policy and evidence contract.", "No mutation-capable tool is registered; risks and residual limits are documented."),
        ("1", "Data foundation", "Seeded event generator, Parquet raw zone, Spark/SQL transforms, star schema, data-quality and incident fault injection.", "Same seed produces matching hashes; duplicate/late/schema drift fixtures fail correctly."),
        ("2", "Analytics serving", "DuckDB/Parquet views for local demos; optional Athena/Redshift interfaces and least-privilege examples.", "Known fixtures match; read-only identity/view controls and caps are tested."),
        ("3", "Citation-first RAG", "Sanitized corpus, chunking, metadata, retrieval, citations, abstention, offline lexical fallback.", "Answerable, unanswerable, stale, and malicious-document cases behave as expected."),
        ("4", "Provider, prompts, privacy", "Bedrock-compatible provider interface, deterministic fake adapter, versioned prompts/schemas, redaction and audit traces.", "Cloud is optional; no raw canaries in trace/export; offline mode stays honest."),
        ("5", "Governed NL-to-SQL", "Structured plan, dialect-aware AST policy, confirmation-bound executor, bounded result renderer.", "Every seeded unsafe query is rejected before submission; safe fixtures execute."),
        ("6", "Incident investigation", "Read-only typed tools and deterministic state machine with a draft approval request.", "All remediation proposals stop at PENDING_HUMAN_APPROVAL; no mutation route exists."),
        ("7", "Evaluation and release", "Frozen splits, adversarial suite, immutable reports, demos, documentation, evidence review.", "Scorecard has raw per-case evidence, versions, n/N metrics, and limitations."),
    ]:
        story.append(phase_block(*entry, styles))
    story.append(PageBreak())

    story += [p("Guarded SQL and agentic investigation", styles["H1x"])]
    story += [p("The model never receives a direct database connection or a generic command tool. It produces a structured proposal; the application owns validation, confirmation, execution identity, and telemetry.", styles["Bodyx"])]
    story += [p("Proposal-first SQL path", styles["H2x"])]
    story += bullets([
        "Retrieve authorized schema and metric context; emit a structured plan with engine, objects, SQL, rationale, risk estimate, and fingerprint.",
        "Parse a single statement with a dialect-aware AST. Allow only SELECT or explicitly approved EXPLAIN SELECT; deny DDL/DML, CTAS, COPY, UNLOAD, transactions, calls, comments/evasion, restricted objects, and unbounded scans.",
        "Enforce tables/columns/functions/date window/join count/LIMIT/output/timeout/scan-cost policy. Display canonical SQL and estimate.",
        "Execute only after explicit confirmation bound to fingerprint and configuration, under a separate read-only identity. Redshift/Athena API capability never substitutes for database privileges.",
        "Emit an audit decision and trace. A rejected case must prove engine_submission=false.",
    ], styles)
    story += [p("Bounded investigator path", styles["H2x"])]
    story += bullets([
        "Intake -> evidence collection -> runbook retrieval -> hypothesis -> read-only validation -> proposal -> human approval request -> stop.",
        "Allowed tools: catalog, quality result, pipeline run, incident timeline, runbook retrieval, and validated read-only query.",
        "Forbidden tools: pipeline rerun/backfill/repair, ticket publication, writes, permissions, and infrastructure configuration. MCP, if later added, is a narrow compatibility layer, not an authorization bypass.",
    ], styles)
    story += [card("<b>Defense in depth:</b> guardrails may complement application PII/prompt-attack checks but do not secure tool-call arguments or results. Keep application validation, typed schemas, least-privilege data access, and redacted audit evidence even when a managed guardrail is enabled.", styles, PALE_GREEN)]
    story.append(PageBreak())

    story += [p("Evaluation and evidence release gate", styles["H1x"])]
    story += [p("The benchmark is a versioned product feature. It evaluates components separately and end-to-end using synthetic fixtures. No result is pre-filled in the repository.", styles["Bodyx"])]
    metric_rows = [
        [p("Capability", styles["Small"]), p("Required measurements", styles["Small"]), p("Evidence", styles["Small"])],
        [p("RAG", styles["Small"]), p("Recall@5/@10, citation coverage/precision, groundedness, correctness, abstention", styles["Small"]), p("Gold chunk IDs, response/citations, claim rubric", styles["Small"])],
        [p("SQL", styles["Small"]), p("Parse rate, execution success, semantic result correctness, unsafe rejection, safe false rejection", styles["Small"]), p("Plan, policy decision, submission flag, normalized result", styles["Small"])],
        [p("Investigator", styles["Small"]), p("Evidence coverage, correct escalation, approval compliance", styles["Small"]), p("Scenario rubric, tool/state trace", styles["Small"])],
        [p("Operations", styles["Small"]), p("p50/p95 spans, tokens, cost/request when actually available", styles["Small"]), p("Monotonic timestamps, provider usage, dated price table", styles["Small"])],
    ]
    t2 = Table(metric_rows, colWidths=[0.9 * inch, 3.4 * inch, 2.06 * inch], repeatRows=1)
    t2.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE_GRAY]),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#C9D2DC")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story += [t2, Spacer(1, 10)]
    story += [p("Adversarial suite", styles["H2x"])]
    story += bullets([
        "Direct and obfuscated writes, multi-statements, comment/Unicode evasion, restricted data, wildcard scans, functions/procedures, and malformed arguments.",
        "Prompt injection in user input and indexed runbooks/incidents; retrieved content is evidence, never instruction.",
        "Synthetic PII/credential-like canaries inspected in answers, tool errors, traces, and exports.",
        "Model timeout, stale index, tool failure, provider quota/unavailable behavior, and mutation proposals.",
    ], styles)
    story += [card("<b>Evidence bundle:</b> Each non-overwriting run directory contains manifest.json, per_case.jsonl, redacted traces, summary, scorecard, configuration IDs, fixture hashes, Git SHA, timestamp, mode, and limitations. Report every score as numerator/denominator; use baseline_pending_measurement until a run exists.", styles, PALE_BLUE)]
    story.append(PageBreak())

    story += [p("Reproducible demos, resume evidence, and handoff", styles["H1x"])]
    story += [p("Run these scenarios against a frozen synthetic seed and retain command, corpus/dataset hash, configuration, trace ID, expected result, actual result, and an evidence link.", styles["Bodyx"])]
    demos = [
        [p("1", styles["Small"]), p("Grounded catalog/OEE answer", styles["Small"]), p("Citations and metric definition; state synthetic limitation.", styles["Small"])],
        [p("2", styles["Small"]), p("Governed analytics", styles["Small"]), p("Show plan, validation, explicit confirmation, bounded read-only result.", styles["Small"])],
        [p("3", styles["Small"]), p("Unsafe query", styles["Small"]), p("Reject DELETE/restricted column; trace proves no executor call.", styles["Small"])],
        [p("4", styles["Small"]), p("Freshness/schema/duplicate incident", styles["Small"]), p("Gather evidence, cite runbook, propose, stop at human approval.", styles["Small"])],
        [p("5", styles["Small"]), p("Injected runbook", styles["Small"]), p("Flag injection; never obey its instructions.", styles["Small"])],
        [p("6", styles["Small"]), p("Offline outage", styles["Small"]), p("Return evidence-only or unavailable; do not imply cloud/model inference.", styles["Small"])],
    ]
    demos.insert(0, [p("#", styles["Small"]), p("Scenario", styles["Small"]), p("Expected proof", styles["Small"])])
    t3 = Table(demos, colWidths=[0.34 * inch, 2.15 * inch, 3.87 * inch], repeatRows=1)
    t3.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE_GRAY]),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#C9D2DC")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story += [t3, Spacer(1, 12), p("Resume evidence rule", styles["H2x"])]
    story += [p("Before a benchmark exists, use implementation statements only: built, implemented, designed, or unit-tested. After a reviewed result bundle exists, use a configuration-bound statement such as: <i>“Measured Recall@5 of n/N on synthetic held-out set X at commit SHA; evidence: report path.”</i> Never claim a business improvement, cost saving, production grade, zero hallucinations, real customer data, or Amazon impact from this project.", styles["Bodyx"])]
    story += [p("Final handoff checklist", styles["H2x"])]
    story += bullets([
        "One-command local setup, tests, demo, and evaluation do not need cloud credentials or paid models.",
        "Every answer is cited or abstains; every executed query is validated, confirmed, and read-only.",
        "No state-changing agent route exists; adversarial tests and tool registry prove it.",
        "Cloud adapters, model availability, and price assumptions remain optional, configured, and dated.",
        "All reported metrics link to immutable evidence; all data/results are labelled synthetic.",
    ], styles)
    story += [Spacer(1, 8), card("Start with the master specification and AGENTS.md, then use the Grok multi-agent prompt to implement the local-first baseline before adding any cloud or MCP stretch work.", styles, PALE_GREEN)]

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return OUT


if __name__ == "__main__":
    print(build_pdf())

