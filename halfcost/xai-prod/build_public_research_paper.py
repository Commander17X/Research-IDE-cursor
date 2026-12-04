#!/usr/bin/env python3
"""Public (non-classified) research paper: reducing agent token waste for users."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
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
OUT = ROOT / "xai-prod" / "HalfCost_Public_Research_Paper_Token_Reduction.pdf"

AUTHOR = "Jaimy Koorndijk"
DOC_ID = "HC-PUBLIC-2026-12-04"
TITLE = (
    "HalfCost: Reducing Agent Token Waste via Wake–Context Control "
    "so Users Hit Limits Less Often"
)


def styles():
    base = getSampleStyleSheet()
    return {
        "kicker": ParagraphStyle(
            "kicker",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9,
            textColor=colors.HexColor("#0B6E4F"),
            alignment=TA_CENTER,
            spaceAfter=4,
        ),
        "title": ParagraphStyle(
            "title",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=16,
            leading=20,
            alignment=TA_CENTER,
            spaceAfter=8,
        ),
        "sub": ParagraphStyle(
            "sub",
            parent=base["Normal"],
            fontSize=9.5,
            leading=12.5,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#333333"),
            spaceAfter=6,
        ),
        "h1": ParagraphStyle(
            "h1",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=12.5,
            spaceBefore=11,
            spaceAfter=5,
            textColor=colors.HexColor("#102a20"),
        ),
        "h2": ParagraphStyle(
            "h2",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=10.5,
            spaceBefore=8,
            spaceAfter=4,
            textColor=colors.HexColor("#1a3d30"),
        ),
        "body": ParagraphStyle(
            "body",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=12.2,
            alignment=TA_JUSTIFY,
            spaceAfter=5,
        ),
        "abstract": ParagraphStyle(
            "abstract",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=12,
            alignment=TA_JUSTIFY,
            leftIndent=8,
            rightIndent=8,
            spaceBefore=4,
            spaceAfter=8,
            backColor=colors.HexColor("#f2faf6"),
            borderPadding=6,
        ),
        "mono": ParagraphStyle(
            "mono",
            parent=base["Code"],
            fontName="Courier",
            fontSize=7.5,
            leading=10,
            backColor=colors.HexColor("#f4f4f4"),
            leftIndent=4,
            rightIndent=4,
            spaceBefore=3,
            spaceAfter=6,
        ),
        "cell": ParagraphStyle(
            "cell", parent=base["Normal"], fontName="Helvetica", fontSize=7.5, leading=9.5
        ),
        "cell_b": ParagraphStyle(
            "cell_b",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=7.5,
            leading=9.5,
        ),
        "note": ParagraphStyle(
            "note",
            parent=base["Normal"],
            fontName="Helvetica-Oblique",
            fontSize=8,
            leading=10.5,
            textColor=colors.HexColor("#444444"),
            alignment=TA_JUSTIFY,
            spaceAfter=5,
        ),
    }


def P(text, style):
    return Paragraph(text.replace("\n", "<br/>"), style)


def tbl(headers, rows, widths, st):
    data = [[P(f"<b>{h}</b>", st["cell_b"]) for h in headers]]
    for r in rows:
        data.append([P(str(c), st["cell"]) for c in r])
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B6E4F")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#c8c8c8")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#f3f9f6")],
                ),
            ]
        )
    )
    return t


def footer(canvas, doc):
    canvas.saveState()
    w, h = A4
    canvas.setStrokeColor(colors.HexColor("#0B6E4F"))
    canvas.setLineWidth(0.6)
    canvas.line(0.7 * inch, h - 0.35 * inch, w - 0.65 * inch, h - 0.35 * inch)
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(colors.HexColor("#555555"))
    canvas.drawString(0.7 * inch, h - 0.28 * inch, "PUBLIC RESEARCH PAPER — NOT CLASSIFIED")
    canvas.drawRightString(w - 0.65 * inch, h - 0.28 * inch, DOC_ID)
    canvas.line(0.7 * inch, 0.35 * inch, w - 0.65 * inch, 0.35 * inch)
    canvas.drawCentredString(
        w / 2,
        0.2 * inch,
        f"{AUTHOR}  ·  Page {doc.page}  ·  Token-waste reduction for end users",
    )
    canvas.restoreState()


def build() -> Path:
    st = styles()
    story = []
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    story.append(P("PUBLIC · OPEN RESEARCH · NOT CLASSIFIED", st["kicker"]))
    story.append(P(TITLE, st["title"]))
    story.append(
        P(
            f"<b>{AUTHOR}</b><br/>"
            "Independent researcher — complex systems &amp; AI agent efficiency<br/>"
            f"{DOC_ID} · {ts} · Version halfcost 0.3.0<br/>"
            "Intent: fewer token-limit failures and fewer user complaints — not a job application.",
            st["sub"],
        )
    )
    story.append(HRFlowable(width="100%", thickness=1.2, color=colors.HexColor("#0B6E4F")))
    story.append(Spacer(1, 6))

    story.append(P("<b>Abstract.</b> Users of AI agents (chatbots, coding agents, bots with tools) "
                    "frequently hit token ceilings, slow downs, and bill shocks. Much of that pain "
                    "is not ‘the model is too small’ — it is <b>re-sending old context and bulky tool "
                    "outputs on every wake-up</b>. This paper presents <b>HalfCost</b>, a practical "
                    "control plane that cuts the product <b>W×C</b> (wake-ups × context). On a "
                    "reproducible harness, naive paste-into-chat baselines drop by ~98–99.9% tokens "
                    "under treatment arms; a live long agent session showed ~94–95% of tokens as "
                    "cached re-reads, with ~85% projected cut if re-read volume is largely removed. "
                    "The goal is product kindness: longer useful sessions before limits, clearer "
                    "metrics, and less frustration.", st["abstract"]))

    story.append(P("1. Motivation — why people complain about tokens", st["h1"]))
    story.append(
        P(
            "When an agent ‘runs out of tokens’, users experience truncated answers, forced new chats, "
            "lost continuity, and surprise cost. Providers already ship prompt caching (often ~0.25× "
            "price on cached input). That helps the bill but <b>does not shrink how much text is "
            "re-ingested</b>. If ~95% of tokens are re-reads of prior turns and tool dumps, users still "
            "burn the window fast. Reducing <b>volume</b> is what delays limit hits and reduces complaints.",
            st["body"],
        )
    )

    story.append(P("2. Governing relation", st["h1"]))
    story.append(
        P(
            "TOKENS ≈ W × C\n"
            "COST ≈ Σ [ price(fresh) + price_cached(re_read) + price(output) ]\n\n"
            "W = number of model wake-ups (including empty heartbeats)\n"
            "C = context carried into each wake\n"
            "Cutting W (skip empty wakes) and C (disk pointers, cache, deltas, handoff) "
            "multiplies. Caching alone discounts re-reads; HalfCost tries to delete most of them.",
            st["mono"],
        )
    )

    story.append(P("3. Method (HalfCost stack)", st["h1"]))
    story.append(
        tbl(
            ["Layer", "What users feel", "What the system does"],
            [
                ["Wake Gate", "Fewer useless ‘thinking’ spins", "Heartbeats do not wake the heavy model"],
                ["Disk STATUS / artifacts", "Same work, less chat bloat", "Bulky tool output stays on disk; chat gets a short pointer"],
                ["Shared tool cache", "Less repeat waiting", "Identical tool calls return a digest hit"],
                ["Delta pack", "Shorter ongoing context", "Send changes vs last digest, not the whole history"],
                ["Cliff / handoff", "Clean continue instead of soft-lock", "Reset chat from a handoff file before context cliffs"],
                ["Sticky prefix + cache key", "Faster + cheaper repeats of fixed instructions", "Stable system/tools/rules first; sticky cache key"],
            ],
            [1.3 * inch, 1.9 * inch, 3.0 * inch],
            st,
        )
    )
    story.append(
        P(
            "This fits especially well when agents have a <b>persistent computer / filesystem</b> "
            "(e.g. shared foreverbox-style environments): the disk is already shared; the mistake is "
            "pasting the disk back into the prompt every turn.",
            st["body"],
        )
    )

    story.append(P("4. Evidence", st["h1"]))
    story.append(P("4.1 Controlled harness (A = naive paste, B = HalfCost arms)", st["h2"]))
    story.append(
        tbl(
            ["Experiment", "Token cut", "Notes"],
            [
                ["Bench 40 turns", "~98.3%", "Naive vs HalfCostEngine"],
                ["Shock stack (heartbeats + work)", "~99.8%", "Wake Gate killed empty heartbeats"],
                ["ProductionRuntime 20 turns", "~97.3%", "Pointer-only prepare_turn path"],
                ["A/B 10 replicas — halfcost", "mean 98.34% (sig.)", "Welch test on token totals"],
                ["A/B 10 replicas — shock", "mean 99.88% (sig.)", "p≈0.003"],
                ["A/B 10 replicas — runtime", "mean 99.86% (sig.)", "p≈0"],
            ],
            [2.3 * inch, 1.5 * inch, 2.4 * inch],
            st,
        )
    )
    story.append(P("4.2 Live long agent session (observational)", st["h2"]))
    story.append(
        P(
            "On a real multi-hour coding-agent session, persisted usage showed on the order of "
            "<b>~25–33M total tokens</b> with <b>~94–95% cached re-reads</b>. Projecting a 90% cut of "
            "re-read volume (disk-pointer discipline) yields roughly an <b>~85% reduction</b> in that "
            "session’s token shape — i.e. users would hit the same ceiling much later, or complain less "
            "about ‘why did this eat my quota?’.",
            st["body"],
        )
    )
    story.append(
        P(
            "Limitations: harness token counts use a chars/4 estimator and rate-card USD models; "
            "live numbers come from session usage telemetry. Fleet results will vary; the point is "
            "the mechanism and the magnitude of the re-read tax.",
            st["note"],
        )
    )

    story.append(PageBreak())

    story.append(P("5. How this differs from ‘just use a bigger context’ or ‘just cache’", st["h1"]))
    story.append(
        P(
            "Bigger windows delay pain but raise cost and still re-read history. Cache hit % can look "
            "excellent while users still exhaust quotas — because volume is unchanged. HalfCost changes "
            "defaults: <b>do not paste tool blobs; do not wake on empty heartbeats; hand off before cliffs; "
            "measure reread_share and tokens_per_useful_wake</b>. Those KPIs predict user pain better than "
            "cache-hit vanity metrics.",
            st["body"],
        )
    )

    story.append(P("6. Practical recommendations for product teams", st["h1"]))
    story.append(
        P(
            "1. Default agent loops to write bulky tool output to files; put one-line pointers in chat.<br/>"
            "2. Suppress model wakes on heartbeat-only signals.<br/>"
            "3. Content-address tool results across bots sharing a computer.<br/>"
            "4. Auto-handoff before published soft context cliffs (e.g. rate doubles).<br/>"
            "5. Keep system/tool schemas stable; put volatile user text last; use a sticky cache key.<br/>"
            "6. Show users a simple ‘re-read share’ or ‘context health’ so complaints become diagnosable.<br/>"
            "7. Reproduce with the open harness: halfcost ab / prove / monitor.",
            st["body"],
        )
    )

    story.append(P("7. Reproducibility", st["h1"]))
    story.append(
        P(
            "Reference implementation: halfcost 0.3.0 harness (local). Commands:\n"
            "  halfcost prove\n"
            "  halfcost ab --replicas 10 --turns 40 --variant all\n"
            "  halfcost monitor\n"
            "  halfcost shock --heartbeats 48 --work 40\n"
            "Artifacts: bench/ab_report.json, bench/production_gate.json, logs/metrics.prom",
            st["mono"],
        )
    )

    story.append(P("8. Position vs large platforms (brief)", st["h1"]))
    story.append(
        P(
            "Large platforms invest heavily in models, serving, and datacenter efficiency. Those help. "
            "They do not automatically fix agent UIs that re-paste megabytes of tool logs every turn. "
            "HalfCost is intentionally narrow: <b>user-visible token exhaustion from re-read waste</b>. "
            "It is complementary to model progress, not a substitute for it.",
            st["body"],
        )
    )

    story.append(P("9. Conclusion", st["h1"]))
    story.append(
        P(
            "People complain about tokens when agents waste tokens. The dominant waste observed here is "
            "re-reading. Cutting W×C — wake-ups times context — is a direct path to fewer limit hits, "
            "smoother long jobs, and less support noise. HalfCost is a tested blueprint for that path. "
            "The author’s aim is practical: <b>make capable agents usable longer for ordinary people</b>, "
            "not a hiring pitch.",
            st["body"],
        )
    )

    story.append(P("10. Author", st["h1"]))
    story.append(
        P(
            f"<b>{AUTHOR}</b> — Independent researcher working on complex systems and AI agent efficiency. "
            "This public paper and the HalfCost harness were developed independently to reduce token waste "
            "and the user frustration that follows from it.",
            st["body"],
        )
    )

    story.append(Spacer(1, 8))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#0B6E4F")))
    story.append(
        P(
            "License note for text: share for research and product improvement with attribution. "
            "Companion classified materials (if any) are separate and not required to understand this public paper.",
            st["note"],
        )
    )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(OUT),
        pagesize=A4,
        leftMargin=0.7 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.45 * inch,
        title=TITLE,
        author=AUTHOR,
        subject="Public research on reducing AI agent token waste for end users",
        creator=f"{AUTHOR} — HalfCost public paper",
        keywords="HalfCost,token reduction,agents,W×C,user experience,public research",
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return OUT


if __name__ == "__main__":
    p = build()
    print(p)
    print("bytes", p.stat().st_size)
