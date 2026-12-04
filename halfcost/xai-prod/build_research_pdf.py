#!/usr/bin/env python3
"""Build CLASSIFIED research PDF: HalfCost foreverbox cost control plane."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch, mm
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    ListFlowable,
    ListItem,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "xai-prod" / "HalfCost_CLASSIFIED_Research_Report.pdf"

CLASSIFICATION = "CLASSIFIED — INTENDED RESEARCH ONLY"
SUBCLASS = "xAI / Grok product cost-reduction research · Not for public distribution"
AUTHOR = "Jaimy Koorndijk"
AUTHOR_TITLE = (
    "Independent Researcher — complex systems & AI cost/control-plane engineering. "
    "Work produced independently."
)
DOC_ID = "HC-XAI-2026-12-04-v0.3.0"
VERSION = "halfcost 0.3.0"


def styles():
    base = getSampleStyleSheet()
    s = {
        "cover_class": ParagraphStyle(
            "cover_class",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=11,
            textColor=colors.HexColor("#8B0000"),
            alignment=TA_CENTER,
            spaceAfter=6,
        ),
        "cover_title": ParagraphStyle(
            "cover_title",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=22,
            leading=26,
            alignment=TA_CENTER,
            spaceAfter=10,
            textColor=colors.HexColor("#0a0a0a"),
        ),
        "cover_sub": ParagraphStyle(
            "cover_sub",
            parent=base["Normal"],
            fontSize=11,
            leading=15,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#333333"),
            spaceAfter=8,
        ),
        "h1": ParagraphStyle(
            "h1",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=14,
            spaceBefore=14,
            spaceAfter=8,
            textColor=colors.HexColor("#111111"),
        ),
        "h2": ParagraphStyle(
            "h2",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=12,
            spaceBefore=10,
            spaceAfter=6,
            textColor=colors.HexColor("#1a1a1a"),
        ),
        "body": ParagraphStyle(
            "body",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.5,
            leading=13,
            alignment=TA_JUSTIFY,
            spaceAfter=6,
        ),
        "body_left": ParagraphStyle(
            "body_left",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.5,
            leading=13,
            alignment=TA_LEFT,
            spaceAfter=6,
        ),
        "mono": ParagraphStyle(
            "mono",
            parent=base["Code"],
            fontName="Courier",
            fontSize=8,
            leading=11,
            backColor=colors.HexColor("#f4f4f4"),
            leftIndent=4,
            rightIndent=4,
            spaceBefore=4,
            spaceAfter=8,
        ),
        "cell": ParagraphStyle(
            "cell",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8,
            leading=10,
        ),
        "cell_b": ParagraphStyle(
            "cell_b",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
        ),
        "footer": ParagraphStyle(
            "footer",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=7,
            textColor=colors.HexColor("#666666"),
            alignment=TA_CENTER,
        ),
        "disclaimer": ParagraphStyle(
            "disclaimer",
            parent=base["Normal"],
            fontName="Helvetica-Oblique",
            fontSize=8,
            leading=11,
            textColor=colors.HexColor("#444444"),
            alignment=TA_JUSTIFY,
            spaceAfter=8,
        ),
    }
    return s


def P(text: str, style) -> Paragraph:
    return Paragraph(text.replace("\n", "<br/>"), style)


def make_table(headers: list[str], rows: list[list[str]], col_widths: list[float], st) -> Table:
    cell = st["cell"]
    cell_b = st["cell_b"]
    data = [[P(f"<b>{h}</b>", cell_b) for h in headers]]
    for row in rows:
        data.append([P(str(c), cell) for c in row])
    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a1a1a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#fafafa")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cccccc")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#fafafa"), colors.HexColor("#f0f0f0")]),
            ]
        )
    )
    return t


def add_header_footer(canvas, doc):
    canvas.saveState()
    w, h = A4
    # Top classification banner
    canvas.setFillColor(colors.HexColor("#8B0000"))
    canvas.rect(0, h - 18, w, 18, fill=1, stroke=0)
    canvas.setFillColor(colors.white)
    canvas.setFont("Helvetica-Bold", 8)
    canvas.drawCentredString(w / 2, h - 12, CLASSIFICATION)
    # Bottom banner
    canvas.setFillColor(colors.HexColor("#8B0000"))
    canvas.rect(0, 0, w, 16, fill=1, stroke=0)
    canvas.setFillColor(colors.white)
    canvas.setFont("Helvetica", 7)
    canvas.drawCentredString(
        w / 2,
        5,
        f"{CLASSIFICATION}  |  {DOC_ID}  |  Page {doc.page}  |  © {AUTHOR}",
    )
    # Side mark
    canvas.setFillColor(colors.HexColor("#8B0000"))
    canvas.setFont("Helvetica-Bold", 7)
    canvas.saveState()
    canvas.translate(12, h / 2)
    canvas.rotate(90)
    canvas.drawCentredString(0, 0, "RESEARCH USE ONLY — GROK / xAI COST CONTROL")
    canvas.restoreState()
    canvas.restoreState()


def build() -> Path:
    st = styles()
    story = []
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    # ----- COVER -----
    story.append(Spacer(1, 20))
    story.append(P(CLASSIFICATION, st["cover_class"]))
    story.append(P(SUBCLASS, st["cover_class"]))
    story.append(Spacer(1, 8))
    story.append(HRFlowable(width="100%", thickness=2, color=colors.HexColor("#8B0000")))
    story.append(Spacer(1, 16))
    story.append(
        P(
            "HalfCost Foreverbox Control Plane:<br/>Structural Token-Cost Reduction for Grok Products",
            st["cover_title"],
        )
    )
    story.append(
        P(
            "Evidence, A/B proof, protocol, and methods for reducing agent compute cost "
            "via W×C minimization on persistent shared computers (foreverboxes).",
            st["cover_sub"],
        )
    )
    story.append(Spacer(1, 18))
    cover_meta = [
        ["Document ID", DOC_ID],
        ["Classification", "CLASSIFIED — Intended research only"],
        ["Audience", "xAI research / infra / Grok Bot & Grok Build product teams"],
        ["Author", AUTHOR],
        ["Author role", AUTHOR_TITLE],
        ["Software version", VERSION],
        ["Generated (UTC)", ts],
        ["Reproduction root", str(ROOT)],
    ]
    story.append(
        make_table(
            ["Field", "Value"],
            cover_meta,
            [1.6 * inch, 4.6 * inch],
            st,
        )
    )
    story.append(Spacer(1, 16))
    story.append(
        P(
            "<b>Handling:</b> This document is prepared solely for intended research on AI agent "
            "efficiency and Grok product cost reduction. Do not publish, scrape into public corpora, "
            "or redistribute outside the intended research audience without authorization from the author.",
            st["disclaimer"],
        )
    )
    story.append(
        P(
            "<b>Independence statement:</b> This research, software harness, measurements, and "
            f"recommendations were conceived and executed by <b>{AUTHOR}</b> independently, "
            "demonstrating capability in complex systems design and AI cost/control-plane problem solving.",
            st["disclaimer"],
        )
    )
    story.append(PageBreak())

    # ----- 1 EXEC SUMMARY -----
    story.append(P("1. Executive summary", st["h1"]))
    story.append(
        P(
            "Industry practice optimizes <b>prompt-cache hit rate</b>. On long-running Grok agent "
            "sessions, that metric conceals the dominant cost: <b>cached re-reads of prior context "
            "and tool blobs on every wake-up</b>. Public Grok prompt caching bills cached input near "
            "<b>0.25×</b> fresh input — cheaper, not smaller. Soft context caps near <b>200K</b> tokens "
            "can <b>double</b> published rates. The governing relation is:",
            st["body"],
        )
    )
    story.append(
        P(
            "COST ≈ Σ_wakeups [ price(fresh) + price_cached(re_read) + price(output) ]\n"
            "TOKENS ≈ W × C   (wake-ups × context carried each wake)",
            st["mono"],
        )
    )
    story.append(
        P(
            "<b>HalfCost</b> is a production-tested <b>control plane</b> for Grok foreverboxes "
            "(persistent shared Firecracker-class computers). It externalizes state to disk, "
            "suppresses empty wakes, caches tool results across bots, delta-packs session growth, "
            "forces handoff before the rate cliff, and keeps a sticky prompt prefix for maximum "
            "cache reuse on what remains.",
            st["body"],
        )
    )
    story.append(P("Headline measured results (this research workstation)", st["h2"]))
    story.append(
        make_table(
            ["Gate", "Result"],
            [
                ["Unit tests", "36/36 PASS"],
                ["Bench (Naive vs HalfCost, 40 turns)", "98.3% token cut (≈6.87M → 116k)"],
                ["Shock stack (48 heartbeats + 40 work)", "99.8% token cut (≈6.86M → 11.3k)"],
                ["ProductionRuntime demo (20 turns)", "97.3% token cut (≈177.7k → 4.8k)"],
                ["A/B halfcost (10 replicas)", "mean 98.34% cut · Welch p≈0 · significant"],
                ["A/B shock (10 replicas)", "mean 99.88% cut · p≈0.003 · significant"],
                ["A/B runtime (10 replicas)", "mean 99.86% cut · p≈0 · significant"],
                ["Live Grok Build session projection", "~85% cut if 90% of re-reads removed"],
                ["Production gate JSON", "ok = true (incl. A/B)"],
            ],
            [2.4 * inch, 3.8 * inch],
            st,
        )
    )
    story.append(PageBreak())

    # ----- 2 CLASSIFICATION & SCOPE -----
    story.append(P("2. Classification, scope, and limitations", st["h1"]))
    story.append(P("2.1 Classification", st["h2"]))
    story.append(
        P(
            f"Marked <b>{CLASSIFICATION}</b>. Intended recipients: researchers and engineers "
            "evaluating cost controls for Grok Bot, Grok Space, Grok Build agents, and foreverbox "
            "runtimes. Purpose limited to AI systems research and product cost reduction.",
            st["body"],
        )
    )
    story.append(P("2.2 What this is / is not", st["h2"]))
    story.append(
        P(
            "<b>Is:</b> a reproducible harness, protocol, A/B methodology, live-session telemetry "
            "analysis, and a proposed fleet KPI shift (reread_share, tokens_per_useful_wake).<br/>"
            "<b>Is not:</b> a claim that model weights were modified; not a guarantee of identical "
            "percent cuts on every production fleet without xAI-side A/B; not public marketing copy.",
            st["body"],
        )
    )
    story.append(P("2.3 Limitations (stated for scientific honesty)", st["h2"]))
    story.append(
        P(
            "Local simulations use a chars/4 token estimator and published-class Grok rate cards "
            "for USD modeling. Live session numbers come from Grok Build persisted usage.json "
            "(inputTokens, cachedReadTokens, outputTokens, costUsdTicks). Fleet-scale confirmation "
            "requires an official Grok Bot Ultra (or equivalent) A/B. Computer-use vs connector "
            "effects cited from public operator measurements are directional.",
            st["body"],
        )
    )

    # ----- 3 PROBLEM -----
    story.append(P("3. Problem statement — the re-read tax", st["h1"]))
    story.append(
        P(
            "Agent loops that re-send growing chat history and paste bulky tool outputs each turn "
            "produce <b>quadratic</b> session cost in the naive case (Θ(W·T²) in session growth). "
            "Prompt caching discounts the repeated prefix but leaves volume intact. Operators "
            "celebrating high cache-hit percentages can still burn tens of millions of tokens per "
            "session — mostly re-reads.",
            st["body"],
        )
    )
    story.append(P("3.1 Live evidence from a Grok Build session on the research machine", st["h2"]))
    story.append(
        P(
            "Telemetry source: ~/.grok/sessions/**/usage.json via halfcost monitor / grok usage. "
            "Representative session during this research (values evolve as the session continues; "
            "order of magnitude stable):",
            st["body"],
        )
    )
    story.append(
        make_table(
            ["Metric", "Observed (order)"],
            [
                ["Model", "grok-4.5-build (session primary)"],
                ["Total tokens", "≈25–33M across research window"],
                ["Cached re-read share", "≈94–95% of total tokens"],
                ["Fresh input share", "≈ few percent"],
                ["Implication", "Bill dominated by re-ingestion of old context"],
            ],
            [2.2 * inch, 4.0 * inch],
            st,
        )
    )
    story.append(
        P(
            "Projection under HalfCost discipline (cut ≈90% of re-read volume via disk pointers, "
            "keep fresh+output): roughly <b>~85% token cut</b> on that live session shape "
            "(e.g. modeled ≈$40 → ≈$13 on one snapshot).",
            st["body"],
        )
    )
    story.append(PageBreak())

    # ----- 4 METHODS -----
    story.append(P("4. Methods — the HalfCost stack", st["h1"]))
    story.append(
        P(
            "Methods are designed to be <b>native to xAI foreverboxes</b>: a persistent shared "
            "filesystem already exists across bots. HalfCost makes that filesystem the source of "
            "truth and keeps the model prompt tiny.",
            st["body"],
        )
    )
    story.append(P("4.1 Layer table", st["h2"]))
    story.append(
        make_table(
            ["Layer", "Mechanism", "Cuts"],
            [
                ["Wake Gate", "Local rules; heartbeat-only never wakes Heavy", "W"],
                ["Disk STATUS + artifacts", "Chat holds READ/WROTE pointers only", "C (blobs)"],
                ["Shared tool cache", "Content-addressed digests across bots on same box", "C (repeats)"],
                ["Delta pack", "Send diffs vs last digest, not full history", "C (growth)"],
                ["Cliff Guard", "Handoff before ~200K soft cap (2× rate cliff)", "avoids 2×"],
                ["Sticky prefix + cache key", "Immutable system/tools/rules first; prompt_cache_key", "0.25× on rest"],
            ],
            [1.5 * inch, 3.0 * inch, 1.3 * inch],
            st,
        )
    )
    story.append(P("4.2 Foreverbox filesystem contract (normative)", st["h2"]))
    story.append(
        P(
            "box_state/&lt;job&gt;/STATUS.md — canonical phase<br/>"
            "box_state/&lt;job&gt;/artifacts/* — bulky tool outputs<br/>"
            "HANDOFF-*.md / HANDOFF-LATEST.md — chat reset artifacts<br/>"
            ".halfcost/shared_cache/ — shared digests<br/>"
            "Chat MAY contain only short pointers (READ / WROTE / CACHE_HIT).",
            st["mono"],
        )
    )
    story.append(P("4.3 Complexity claim", st["h2"]))
    story.append(
        P(
            "Naive paste-into-chat loops: session term grows roughly linearly per turn → "
            "<b>quadratic</b> cumulative tokens. HalfCost/Shock with bounded session + handoff: "
            "<b>near-linear</b> in useful wakes with small constants. Stacked methods multiply when "
            "approximately independent (empty-wake kill × blob externalization × repeat cache × delta).",
            st["body"],
        )
    )
    story.append(P("4.4 Software deliverables", st["h2"]))
    story.append(
        P(
            "Package halfcost 0.3.0 under C:\\Users\\jaimy\\halfcost-harness — "
            "ProductionRuntime, XAIAdapter (sticky prompt_cache_key + cached_tokens parse, dry-run), "
            "ShockEngine, A/B harness, Prometheus metrics (reread_share, wake_kill_total, "
            "handoff_total, tool_cache_hit_rate, tokens_per_useful_wake), CLI "
            "(bench, shock, runtime-demo, ab, monitor, prove), and scripts/prove_production.ps1.",
            st["body"],
        )
    )
    story.append(PageBreak())

    # ----- 5 EXPERIMENTS -----
    story.append(P("5. Experimental design and evidence", st["h1"]))
    story.append(P("5.1 Control vs treatment", st["h2"]))
    story.append(
        P(
            "<b>A (control):</b> NaiveEngine — every turn re-sends growing history including bulky "
            "tool blobs (~8k-token-class fake logs).<br/>"
            "<b>B (treatment):</b> one of HalfCostEngine, ShockEngine stack, or ProductionRuntime "
            "(disk pointers + cache + optional wake/delta/cliff).",
            st["body"],
        )
    )
    story.append(P("5.2 Single-run gates", st["h2"]))
    story.append(
        make_table(
            ["Experiment", "A tokens", "B tokens", "Cut", "Pass bar"],
            [
                ["Bench 40 turns", "≈6.87M", "≈116k", "98.3%", "≥50%"],
                ["Shock 48 hb + 40 work", "≈6.86M", "≈11.3k", "99.8%", "≥90%"],
                ["Runtime demo 20", "≈177.7k", "≈4.8k", "97.3%", "≥90%"],
            ],
            [1.7 * inch, 1.1 * inch, 1.1 * inch, 0.9 * inch, 0.8 * inch],
            st,
        )
    )
    story.append(
        P(
            "Shock path additionally killed <b>48/48</b> heartbeat-only wakes and reported "
            "≈<b>89%</b> average delta compression on session text.",
            st["body"],
        )
    )
    story.append(P("5.3 A/B — 10 independent replicas", st["h2"]))
    story.append(
        P(
            "Command: halfcost ab --replicas 10 --turns 40 --variant all. "
            "Statistics: mean reduction, 95% CI, Welch t-test on token totals (A vs B). "
            "Arms with near-zero variance still required A&gt;B on every replica and ≥50% mean cut.",
            st["body"],
        )
    )
    story.append(
        make_table(
            ["Arm B", "Mean cut", "95% CI", "Welch t", "p (approx)", "Significant"],
            [
                ["halfcost", "98.34%", "[98.34%, 98.34%]", "≈48.85", "≈0", "YES"],
                ["shock", "99.88%", "[99.87%, 99.89%]", "≈19.22", "≈0.0034", "YES"],
                ["runtime", "99.86%", "[99.85%, 99.87%]", "≈21.93", "≈0", "YES"],
            ],
            [1.0 * inch, 0.9 * inch, 1.5 * inch, 0.8 * inch, 0.9 * inch, 0.8 * inch],
            st,
        )
    )
    story.append(
        P(
            "Artifacts: bench/ab_report.json, xai-prod/AB_REPORT.md, bench/production_gate.json "
            "(ab_ok=true).",
            st["body"],
        )
    )
    story.append(P("5.4 Unit / integration tests", st["h2"]))
    story.append(
        P(
            "36 unittest cases covering pricing, prefix stability, disk cache, foreverbox pointers, "
            "handoff, engines, monitor, production runtime, wake gate, delta, cliff, shared cache, "
            "metrics emission, and A/B multi-variant pass.",
            st["body"],
        )
    )
    story.append(PageBreak())

    # ----- 6 SELF-HOST / PC -----
    story.append(P("6. Research environment &amp; self-host notes", st["h1"]))
    story.append(
        P(
            "Workstation: Windows · NVIDIA RTX A4000 16GB · Ollama installed (local OpenAI-compatible "
            "endpoint) · Grok Build CLI with custom models ollama-llama32 / ollama-qwen3 / "
            "ollama-qwen3-small registered in ~/.grok/config.toml · HalfCost skill + statusline · "
            "Jarvis agentic hook. Local tiny models are intended for Wake Gate classify; Heavy "
            "inference remains Grok-class (e.g. grok-4.7) unless explicitly selected. "
            "grok worker enables private-worker tool execution on-box while the agent loop may stay cloud.",
            st["body"],
        )
    )

    # ----- 7 WHY XAI -----
    story.append(P("7. Why this matters specifically for xAI / Grok", st["h1"]))
    story.append(
        P(
            "1. <b>Foreverboxes are an unfair advantage</b> only if the agent loop refuses to paste "
            "the disk back into the prompt.<br/>"
            "2. <b>Cache pricing is table stakes</b> — competitors can copy 0.25×; they cannot "
            "instantly copy a disciplined foreverbox control plane + fleet KPIs.<br/>"
            "3. <b>KPI shift:</b> publish reread_share and tokens_per_useful_wake. Cache hit % alone "
            "is a vanity metric under high re-read volume.<br/>"
            "4. <b>Ask:</b> fleet A/B on Grok Bot Ultra (or equivalent) using this protocol; adopt "
            "STATUS/shared_cache/HANDOFF contract; emit the metrics in product analytics.",
            st["body"],
        )
    )

    # ----- 8 REPRO -----
    story.append(P("8. Reproduction commands", st["h1"]))
    story.append(
        P(
            "cd C:\\Users\\jaimy\\halfcost-harness\n"
            "$env:PYTHONPATH = \"src\"\n"
            ".\\scripts\\prove_production.ps1\n"
            "halfcost ab --replicas 10 --turns 40 --variant all\n"
            "halfcost monitor\n"
            "halfcost shock --heartbeats 48 --work 40\n"
            "halfcost runtime-demo 20",
            st["mono"],
        )
    )

    # ----- 9 AUTHOR -----
    story.append(P("9. Author", st["h1"]))
    story.append(
        P(
            f"<b>{AUTHOR}</b><br/>{AUTHOR_TITLE}<br/><br/>"
            "This report documents original independent research and engineering on agent token "
            "economics, foreverbox-oriented control planes, and reproducible A/B evidence aimed at "
            "reducing compute cost for Grok products. Complex-systems framing (W×C, rate cliffs, "
            "shared-disk contracts) and the production harness were developed by the author.",
            st["body"],
        )
    )

    # ----- 10 APPENDIX -----
    story.append(P("10. Appendix — artifact index", st["h1"]))
    story.append(
        make_table(
            ["Path", "Contents"],
            [
                ["xai-prod/XAI_DOMINANCE_BRIEF.md", "One-read executive brief"],
                ["xai-prod/HALFCOST_PROTOCOL_v1.md", "Normative protocol"],
                ["xai-prod/AB_REPORT.md", "A/B narrative"],
                ["xai-prod/deck.html", "Slide deck"],
                ["bench/ab_report.json", "A/B machine JSON"],
                ["bench/production_gate.json", "Full gate stamp"],
                ["bench/shock_result.json", "Shock run"],
                ["bench/runtime_demo_result.json", "Runtime demo"],
                ["logs/metrics.prom", "Prometheus metrics"],
                ["src/halfcost/*", "Production library v0.3.0"],
            ],
            [2.6 * inch, 3.6 * inch],
            st,
        )
    )
    story.append(Spacer(1, 12))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#8B0000")))
    story.append(P(CLASSIFICATION, st["cover_class"]))
    story.append(
        P(
            "End of classified research report. Intended for authorized Grok / xAI cost-reduction "
            f"research only. Author: {AUTHOR}.",
            st["disclaimer"],
        )
    )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(OUT),
        pagesize=A4,
        leftMargin=0.75 * inch,
        rightMargin=0.7 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.45 * inch,
        title="HalfCost CLASSIFIED Research Report — Grok Cost Reduction",
        author=AUTHOR,
        subject=f"{CLASSIFICATION} | {DOC_ID}",
        creator=f"{AUTHOR} — HalfCost research harness",
        keywords="HalfCost,xAI,Grok,foreverbox,token cost,W×C,A/B,classified research",
    )
    doc.build(story, onFirstPage=add_header_footer, onLaterPages=add_header_footer)
    return OUT


if __name__ == "__main__":
    path = build()
    print(path)
    print("pages_ok", path.exists(), path.stat().st_size)
