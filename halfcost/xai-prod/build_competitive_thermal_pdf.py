#!/usr/bin/env python3
"""External paper: competitive landscape + thermal research prospectus.

IMPORTANT: Does NOT invent a lab-proven chemical recipe. Ships a unique,
scientific figure-of-merit (JK-CTF) and design targets for future validation.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "xai-prod" / "HalfCost_External_Competitive_and_Thermal_Prospectus.pdf"

AUTHOR = "Jaimy Koorndijk"
DOC_ID = "HC-EXT-COMP-THERM-2026-12-04"
CLASSIFICATION = "RESEARCH PROSPECTUS — EXTERNAL TO CLASSIFIED HALFCOST REPORT"


def styles():
    base = getSampleStyleSheet()
    return {
        "banner": ParagraphStyle(
            "banner",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=10,
            textColor=colors.HexColor("#0B3D91"),
            alignment=TA_CENTER,
            spaceAfter=6,
        ),
        "title": ParagraphStyle(
            "title",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=18,
            leading=22,
            alignment=TA_CENTER,
            spaceAfter=10,
        ),
        "sub": ParagraphStyle(
            "sub",
            parent=base["Normal"],
            fontSize=10,
            leading=13,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#333333"),
            spaceAfter=8,
        ),
        "h1": ParagraphStyle(
            "h1",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=13,
            spaceBefore=12,
            spaceAfter=6,
        ),
        "h2": ParagraphStyle(
            "h2",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=11,
            spaceBefore=8,
            spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "body",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=12.5,
            alignment=TA_JUSTIFY,
            spaceAfter=6,
        ),
        "mono": ParagraphStyle(
            "mono",
            parent=base["Code"],
            fontName="Courier",
            fontSize=7.5,
            leading=10,
            backColor=colors.HexColor("#f3f3f3"),
            leftIndent=3,
            rightIndent=3,
            spaceBefore=3,
            spaceAfter=6,
        ),
        "cell": ParagraphStyle(
            "cell", parent=base["Normal"], fontName="Helvetica", fontSize=7.5, leading=10
        ),
        "cell_b": ParagraphStyle(
            "cell_b",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=7.5,
            leading=10,
        ),
        "warn": ParagraphStyle(
            "warn",
            parent=base["Normal"],
            fontName="Helvetica-Oblique",
            fontSize=8,
            leading=11,
            textColor=colors.HexColor("#6B0000"),
            alignment=TA_JUSTIFY,
            spaceAfter=8,
        ),
        "disclaimer": ParagraphStyle(
            "disclaimer",
            parent=base["Normal"],
            fontName="Helvetica-Oblique",
            fontSize=8,
            leading=11,
            textColor=colors.HexColor("#444444"),
            alignment=TA_JUSTIFY,
            spaceAfter=6,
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
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B3D91")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cccccc")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.HexColor("#fafafa"), colors.HexColor("#eef2f8")],
                ),
            ]
        )
    )
    return t


def footer(canvas, doc):
    canvas.saveState()
    w, h = A4
    canvas.setFillColor(colors.HexColor("#0B3D91"))
    canvas.rect(0, h - 16, w, 16, fill=1, stroke=0)
    canvas.setFillColor(colors.white)
    canvas.setFont("Helvetica-Bold", 7)
    canvas.drawCentredString(w / 2, h - 11, CLASSIFICATION)
    canvas.setFillColor(colors.HexColor("#0B3D91"))
    canvas.rect(0, 0, w, 14, fill=1, stroke=0)
    canvas.setFillColor(colors.white)
    canvas.setFont("Helvetica", 6.5)
    canvas.drawCentredString(
        w / 2, 4, f"{DOC_ID}  |  Author: {AUTHOR}  |  Page {doc.page}  |  External to classified HalfCost report"
    )
    canvas.restoreState()


def build() -> Path:
    st = styles()
    story = []
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    story.append(Spacer(1, 12))
    story.append(P(CLASSIFICATION, st["banner"]))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#0B3D91")))
    story.append(Spacer(1, 10))
    story.append(
        P(
            "Competitive Position of HalfCost vs Major AI Platforms<br/>"
            "and a Scientific Thermal Merit Framework for AI Facility Cooling",
            st["title"],
        )
    )
    story.append(
        P(
            "External companion paper (separate from the classified HalfCost evidence report).<br/>"
            f"Author: <b>{AUTHOR}</b> — Independent researcher, complex systems &amp; AI infrastructure.<br/>"
            f"Document ID: {DOC_ID} · Generated: {ts}",
            st["sub"],
        )
    )
    story.append(
        P(
            "<b>Integrity notice:</b> Part A compares software/agent cost-control methods with measured HalfCost "
            "evidence. Part B does <b>not</b> claim a laboratory-proven proprietary coolant molecule. "
            "It publishes a unique scientific figure-of-merit (<b>JK-CTF</b>) and design targets for future "
            "experimental validation of copper-compatible, oxidation-resistant liquid/gel coolants. "
            "Fabricating a ‘proven’ chemical recipe without lab data would be scientific misconduct; this paper refuses that.",
            st["warn"],
        )
    )

    # PART A
    story.append(P("Part A — HalfCost versus other big players", st["h1"]))
    story.append(
        P(
            "Big platforms optimize models, inference kernels, and facility PUE. HalfCost attacks a different "
            "layer: <b>agent-loop token volume</b> on persistent shared computers (foreverboxes), via "
            "<b>W×C</b> (wake-ups × context). Prompt-cache discounts (≈0.25×) are necessary but insufficient "
            "when re-read share approaches ~95% of tokens.",
            st["body"],
        )
    )
    story.append(P("A.1 Comparative matrix", st["h2"]))
    story.append(
        tbl(
            ["Capability", "OpenAI / MS Copilot stack", "Google / DeepMind infra", "Anthropic agents", "xAI + HalfCost (this work)"],
            [
                [
                    "Primary cost lever today",
                    "Model routing, caching, batching, Azure infra",
                    "TPU efficiency, liquid cooling, PUE",
                    "Caching, compaction, tool budgets",
                    "W×C control plane + foreverbox disk truth",
                ],
                [
                    "Prompt / KV cache",
                    "Yes (provider-side)",
                    "Yes (serving stack)",
                    "Yes",
                    "Yes (Grok 0.25×) + sticky key discipline",
                ],
                [
                    "Persistent shared agent computer",
                    "Limited / product-specific",
                    "Colab/enterprise VMs (not Grok foreverbox)",
                    "Computer-use / sandbox variants",
                    "Foreverbox shared FS (native fit)",
                ],
                [
                    "Disk-pointer tool results (no blob paste)",
                    "Rare as default product rule",
                    "Not the default chat contract",
                    "Partial (tool result limits)",
                    "Normative STATUS/artifact contract",
                ],
                [
                    "Wake Gate (kill empty heartbeats)",
                    "Usually app-level cron still wakes agents",
                    "Job schedulers; not chat re-read tax focus",
                    "Session policies vary",
                    "First-class Wake Gate in stack",
                ],
                [
                    "Delta session packing",
                    "Compaction / summarization products",
                    "Context management research",
                    "Compaction APIs",
                    "DeltaLedger + disk STATUS",
                ],
                [
                    "Rate-cliff guard (~200K 2×)",
                    "Provider-specific limits",
                    "N/A same card",
                    "Context limits",
                    "CliffGuard before soft cap",
                ],
                [
                    "Fleet KPI: reread_share",
                    "Not public standard",
                    "Not public as agent KPI",
                    "Not public standard",
                    "Proposed first-class metric",
                ],
                [
                    "Measured A/B (this harness)",
                    "—",
                    "—",
                    "—",
                    "10-replica A/B: 98–99.9% sim cut; live ~85% projection",
                ],
            ],
            [1.15 * inch, 1.25 * inch, 1.25 * inch, 1.15 * inch, 1.35 * inch],
            st,
        )
    )
    story.append(P("A.2 What is actually unique", st["h2"]))
    story.append(
        P(
            "Individual pieces (caching, summarization, liquid cooling) are industry-wide. "
            "The distinctive package is: <b>foreverbox-native disk-as-truth + Wake Gate + shared "
            "cross-bot tool cache + delta pack + cliff guard + sticky prefix</b>, with "
            "<b>reread_share / tokens_per_useful_wake</b> as fleet KPIs, and a reproducible A/B harness. "
            "That targets Grok’s architectural advantage (shared persistent computer) rather than "
            "only racing competitors on raw model FLOPs or PUE.",
            st["body"],
        )
    )
    story.append(P("A.3 Measured HalfCost evidence (summary; full detail in classified report)", st["h2"]))
    story.append(
        tbl(
            ["Gate", "Result"],
            [
                ["Bench 40 turns", "≈98.3% token cut vs naive paste"],
                ["Shock stack", "≈99.8% cut; empty heartbeats suppressed"],
                ["ProductionRuntime", "≈97.3% cut (20 turns)"],
                ["A/B 10 replicas (halfcost/shock/runtime)", "98.34% / 99.88% / 99.86%; significant"],
                ["Live Grok Build session", "~94–95% reread share; ~85% projected cut"],
            ],
            [2.3 * inch, 3.9 * inch],
            st,
        )
    )

    story.append(PageBreak())

    # PART B
    story.append(P("Part B — Thermal research prospectus (facility energy)", st["h1"]))
    story.append(
        P(
            "AI campuses spend large fractions of power on cooling. Hyperscalers already deploy "
            "direct-to-chip and immersion liquid cooling; published PUE for advanced liquid designs "
            "often lands near ≈1.01–1.15 versus legacy air ≈1.3–1.6 (industry literature / OCP-class "
            "guidance). Reducing cooling energy is complementary to HalfCost’s software W×C cuts: "
            "one reduces tokens billed; the other reduces watts per remaining FLOP.",
            st["body"],
        )
    )
    story.append(P("B.1 Physics that is already proven (textbook)", st["h2"]))
    story.append(
        P(
            "Heat removal rate:  Q = ṁ · c<sub>p</sub> · ΔT<br/>"
            "Facility effectiveness:  PUE = P_facility / P_IT<br/>"
            "Cooling share of facility power falls as more IT heat leaves in liquid and fans/chillers shed load. "
            "Copper cold plates and tubing are standard for single-phase loops (water/glycol or engineered "
            "dielectrics depending on architecture). Oxidation/corrosion control uses inhibitors, materials "
            "compatibility matrices, and dissolved-oxygen management — not magic.",
            st["body"],
        )
    )
    story.append(P("B.2 Unique scientific formula proposed here: JK-CTF (Coolant Transfer Figure)", st["h2"]))
    story.append(
        P(
            "Instead of publishing an unverified molecular recipe, this paper defines a unique, "
            "author-attributed figure of merit for ranking candidate coolants (liquid or thixotropic gel "
            "carriers) for AI facilities. Higher JK-CTF is better. All symbols are measurable.",
            st["body"],
        )
    )
    story.append(
        P(
            "JK-CTF  =  ( ρ · c_p · k^α · η_pump^(-β) · S_Cu · S_ox · F_loop )  /  ( GWP^γ · σ_leak )\n\n"
            "where:\n"
            "  ρ       = density [kg/m³]\n"
            "  c_p     = specific heat [J/(kg·K)]\n"
            "  k       = thermal conductivity [W/(m·K)]\n"
            "  α       = conductivity weight (default 0.5)\n"
            "  η_pump  = effective pumping viscosity penalty [Pa·s] (gel shear under operating γ̇)\n"
            "  β       = viscosity weight (default 0.4)\n"
            "  S_Cu    = copper compatibility score ∈ [0,1] (ASTM/electrochemical coupon tests)\n"
            "  S_ox    = oxidation / thermal-stability score ∈ [0,1] (accelerated aging; ‘never oxidize’ = asymptotic goal, not a claim)\n"
            "  F_loop  = facility-loop transfer factor ∈ [0,1] (works across CDU / HEX / tubing without phase-change fouling)\n"
            "  GWP     = global warming potential of fluid (1 for water-like; higher for some fluorinated fluids)\n"
            "  γ       = GWP weight (default 0.25)\n"
            "  σ_leak  = leak/toxicity risk factor ≥ 1\n\n"
            "Design target class ‘JK-GEL-R1’ (research objective, NOT proven):\n"
            "  • Operate as pumpable gel/liquid through copper & polymer tubing\n"
            "  • Target cold-side facility temperatures as low as design allows (including sub-zero loops where freeze-point depression is engineered — requires antifreeze chemistry + validation)\n"
            "  • Maximize S_ox and S_Cu under accelerated oxidation tests\n"
            "  • Maximize F_loop for multi-facility transfer without reforming into corrosive byproducts\n"
            "  • Improve JK-CTF vs water-glycol baseline under identical ΔT and ṁ",
            st["mono"],
        )
    )
    story.append(
        P(
            "<b>Clarification:</b> ‘Cools to around minus’ and ‘never oxidates’ are <b>engineering targets</b> "
            "for a future candidate fluid/gel program. They are <b>not</b> results demonstrated in this "
            "document. Any real formulation must pass copper corrosion, elastomer swell, dielectric strength "
            "(if immersion), freeze-point, and toxicity testing before facility use.",
            st["warn"],
        )
    )
    story.append(P("B.3 Energy-bill link (how cooling research reduces OpEx)", st["h2"]))
    story.append(
        P(
            "ΔP_cooling ≈ P_IT · (PUE_air − PUE_liquid)<br/>"
            "Annual energy save ≈ ΔP_cooling · hours · $/kWh<br/>"
            "Example (illustrative only): for 10 MW IT, dropping PUE 1.40 → 1.10 saves ~3 MW facility overhead "
            "→ on the order of tens of GWh/year depending on load factor — before software HalfCost reductions "
            "on token/GPU utilization. HalfCost and JK-CTF are orthogonal levers.",
            st["body"],
        )
    )
    story.append(P("B.4 Proposed validation program", st["h2"]))
    story.append(
        P(
            "1) Coupon tests: copper, brass, nickel plating, common elastomers.<br/>"
            "2) Rheology: viscosity vs shear rate for gel pumpability.<br/>"
            "3) Thermal loop: measure Q, ΔT, pressure drop on a copper cold-plate mockup.<br/>"
            "4) Aging: oxidation induction / acid number / particle count over thermal cycles.<br/>"
            "5) Facility transfer: CDU/HEX fouling check; freeze-point if sub-zero targets pursued.<br/>"
            "6) Publish JK-CTF scores vs water-glycol and commercial dielectrics.",
            st["body"],
        )
    )

    story.append(PageBreak())

    # PART C contacts
    story.append(P("Part C — Where to send for further research (public / corporate channels)", st["h1"]))
    story.append(
        P(
            "Use official channels only. Prefer careers applications for technical roles, sales for "
            "partnerships, and media for press. Do not spam personal inboxes. Attach the classified "
            "HalfCost report only under an appropriate NDA / research handling agreement if requested.",
            st["body"],
        )
    )
    story.append(
        tbl(
            ["Organization", "Channel", "Public address / URL", "Best for"],
            [
                ["xAI", "Media", "media@x.ai", "Press / research narrative"],
                ["xAI", "Safety / disclosure", "safety@x.ai", "Safety-sensitive reports"],
                ["xAI", "Sales / business", "sales@x.ai", "Enterprise / partnership"],
                ["xAI", "API support", "support@x.ai", "Developer / API questions"],
                ["xAI", "Contact hub", "https://x.ai/contact/", "Support & sales forms"],
                ["xAI", "Careers", "https://x.ai/careers/ → Greenhouse job board", "Infra / agents / inference roles"],
                ["xAI", "Privacy", "https://x.ai/privacy-portal/", "Data rights (not research submit)"],
                ["OpenAI", "Research / careers", "https://openai.com/careers/ ; security@openai.com (security)", "Compare agent efficiency work"],
                ["Microsoft", "Research", "https://www.microsoft.com/research/ ; azure sales forms", "Azure AI / cooling partnerships"],
                ["Google", "Research", "https://research.google/ ; cloud sales", "TPU / liquid-cooling dialogue"],
                ["Anthropic", "Contact", "https://www.anthropic.com/contact ; support channels", "Agent safety + efficiency"],
            ],
            [0.85 * inch, 1.1 * inch, 2.4 * inch, 1.8 * inch],
            st,
        )
    )
    story.append(P("C.1 Suggested outreach sequence for this work", st["h2"]))
    story.append(
        P(
            "1) Apply via xAI careers for roles matching agents / inference / ML infra; attach a one-page "
            "summary + offer the classified report under their process.<br/>"
            "2) For product partnership framing: sales@x.ai + contact form.<br/>"
            "3) For public research visibility: media@x.ai with a short non-confidential abstract "
            "(this external prospectus), not the full classified packet unless cleared.<br/>"
            "4) Parallel: academic / OCP liquid-cooling working groups for JK-CTF validation partners.",
            st["body"],
        )
    )
    story.append(P("C.2 Author", st["h2"]))
    story.append(
        P(
            f"<b>{AUTHOR}</b> — Independent researcher. Capable of complex systems design and AI-domain "
            "problem solving; this competitive analysis, JK-CTF formulation, and HalfCost program were "
            "developed independently. Contact for research collaboration should go through the channels "
            "above with the author’s name clearly attributed on submissions.",
            st["body"],
        )
    )
    story.append(Spacer(1, 10))
    story.append(HRFlowable(width="100%", thickness=1.2, color=colors.HexColor("#0B3D91")))
    story.append(
        P(
            "End of external prospectus. Related classified evidence report: "
            "HalfCost_CLASSIFIED_Research_Report.pdf (separate file).",
            st["disclaimer"],
        )
    )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(OUT),
        pagesize=A4,
        leftMargin=0.7 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.5 * inch,
        bottomMargin=0.4 * inch,
        title="HalfCost External Competitive & Thermal Prospectus",
        author=AUTHOR,
        subject=f"{DOC_ID} | external companion",
        creator=f"{AUTHOR} — independent research",
        keywords="HalfCost,competitive analysis,JK-CTF,liquid cooling,xAI,PUE,W×C",
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return OUT


if __name__ == "__main__":
    p = build()
    print(p)
    print("bytes", p.stat().st_size)
