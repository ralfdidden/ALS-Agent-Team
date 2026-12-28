#!/usr/bin/env python3
"""Generate the ALS-Agent-Team BPMN 2.0 Process Diagram (`docs/bpmn_process.png`).

Follows the normative specification in `docs/BPMN_SPEC.md`, including the 3-tier
AI Task Visual Convention:
  - Deterministic Task (no AI badge, white fill)
  - Hybrid AI-Assisted Task (`AI+` pill badge, soft violet fill, deterministic fallback)
  - AI-Driven Task (`AI` solid violet pill badge, light violet fill, Gemini primary)
"""

from __future__ import annotations

import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

W, H = 2960, 2160
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = FONT_BOLD if bold else FONT_REG
    return ImageFont.truetype(path, size)


def draw_dashed_line(
    draw: ImageDraw.ImageDraw,
    p1: tuple[float, float],
    p2: tuple[float, float],
    color: str,
    width: int = 3,
    dash: int = 12,
    gap: int = 9,
) -> None:
    x1, y1 = p1
    x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    dist = math.hypot(dx, dy)
    if dist < 1:
        return
    ux, uy = dx / dist, dy / dist
    pos = 0.0
    while pos < dist:
        end = min(dist, pos + dash)
        draw.line(
            [(x1 + ux * pos, y1 + uy * pos), (x1 + ux * end, y1 + uy * end)],
            fill=color,
            width=width,
        )
        pos += dash + gap


def draw_arrow(
    draw: ImageDraw.ImageDraw,
    pts: list[tuple[float, float]],
    color: str = "#475569",
    width: int = 3,
    dashed: bool = False,
    head_len: int = 14,
    head_w: int = 7,
) -> None:
    for a, b in zip(pts, pts[1:]):
        if dashed:
            draw_dashed_line(draw, a, b, color=color, width=width)
        else:
            draw.line([a, b], fill=color, width=width)
    # Arrowhead on last segment
    x1, y1 = pts[-2]
    x2, y2 = pts[-1]
    dx, dy = x2 - x1, y2 - y1
    dist = math.hypot(dx, dy)
    if dist < 1:
        return
    ux, uy = dx / dist, dy / dist
    px, py = -uy, ux
    tip = (x2, y2)
    left = (x2 - ux * head_len + px * head_w, y2 - uy * head_len + py * head_w)
    right = (x2 - ux * head_len - px * head_w, y2 - uy * head_len - py * head_w)
    draw.polygon([tip, left, right], fill=color)


def draw_timer_event(draw: ImageDraw.ImageDraw, cx: int, cy: int, label_lines: list[str], r: int = 30) -> None:
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill="#ecfdf5", outline="#0f766e", width=4)
    draw.ellipse([cx - r + 7, cy - r + 7, cx + r - 7, cy + r - 7], outline="#0f766e", width=2)
    # Clock hands
    draw.line([(cx, cy), (cx, cy - 13)], fill="#0f766e", width=3)
    draw.line([(cx, cy), (cx + 10, cy + 5)], fill="#0f766e", width=3)
    f = _font(17, bold=True)
    for i, ln in enumerate(label_lines):
        draw.text((cx, cy + r + 14 + i * 21), ln, fill="#334155", font=f, anchor="mm")


def draw_user_start(draw: ImageDraw.ImageDraw, cx: int, cy: int, label_lines: list[str], color: str = "#6d28d9", r: int = 30) -> None:
    bg = "#f5f3ff" if color == "#6d28d9" else "#f8fafc"
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=bg, outline=color, width=4)
    tri = [(cx - 8, cy - 12), (cx - 8, cy + 12), (cx + 13, cy)]
    draw.polygon(tri, fill=color)
    f = _font(17, bold=True)
    for i, ln in enumerate(label_lines):
        draw.text((cx, cy + r + 15 + i * 21), ln, fill="#334155", font=f, anchor="mm")


def draw_end_event(draw: ImageDraw.ImageDraw, cx: int, cy: int, label_lines: list[str], color: str = "#0f766e", r: int = 29) -> None:
    bg = "#f5f3ff" if color == "#6d28d9" else "#ecfdf5" if color == "#0f766e" else "#fff1f2"
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=bg, outline=color, width=6)
    f = _font(17, bold=True)
    for i, ln in enumerate(label_lines):
        draw.text((cx, cy + r + 16 + i * 21), ln, fill="#1e293b", font=f, anchor="mm")


def draw_abort_event(draw: ImageDraw.ImageDraw, cx: int, cy: int, label: str, r: int = 27) -> None:
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill="#fff1f2", outline="#be123c", width=5)
    d = 10
    draw.line([(cx - d, cy - d), (cx + d, cy + d)], fill="#be123c", width=4)
    draw.line([(cx - d, cy + d), (cx + d, cy - d)], fill="#be123c", width=4)
    draw.text((cx, cy + r + 16), label, fill="#be123c", font=_font(17, bold=True), anchor="mm")


def draw_gateway(draw: ImageDraw.ImageDraw, cx: int, cy: int, label: str = "", r: int = 32) -> None:
    pts = [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
    draw.polygon(pts, fill="#fffbeb", outline="#b45309", width=4)
    d = 9
    draw.line([(cx - d, cy - d), (cx + d, cy + d)], fill="#b45309", width=4)
    draw.line([(cx - d, cy + d), (cx + d, cy - d)], fill="#b45309", width=4)
    if label:
        draw.text((cx, cy - r - 15), label, fill="#92400e", font=_font(17, bold=True), anchor="mm")


def draw_artifact(draw: ImageDraw.ImageDraw, cx: int, cy: int, label: str, color: str = "#1d4ed8") -> None:
    w, h = 48, 60
    x1, y1 = cx - w // 2, cy - h // 2
    x2, y2 = x1 + w, y1 + h
    fold = 15
    poly = [(x1, y1), (x2 - fold, y1), (x2, y1 + fold), (x2, y2), (x1, y2)]
    fill = "#f8fafc"
    draw.polygon(poly, fill=fill, outline=color, width=3)
    draw.line([(x2 - fold, y1), (x2 - fold, y1 + fold), (x2, y1 + fold)], fill=color, width=2)
    # Document lines
    for ly in (y1 + 24, y1 + 35, y1 + 46):
        draw.line([(x1 + 9, ly), (x2 - 9, ly)], fill=color, width=2)
    draw.text((cx, y2 + 16), label, fill="#1e293b", font=_font(16, bold=True), anchor="mm")


def draw_task(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    w: int,
    h: int,
    title: str,
    subtitle: str,
    accent: str = "#0f766e",
    ai_tier: str = "deterministic",  # "deterministic" | "hybrid" | "ai"
) -> tuple[int, int, int, int]:
    """Draw a BPMN Agent Task box following the 3-tier AI visual convention."""
    if ai_tier == "ai":
        fill = "#f3e8ff"
        border = "#6d28d9"
        bw = 5
    elif ai_tier == "hybrid":
        fill = "#faf5ff"
        border = "#7c3aed"
        bw = 4
    else:
        fill = "#ffffff"
        border = accent
        bw = 3

    # Subtle drop shadow
    draw.rounded_rectangle([x + 3, y + 4, x + w + 3, y + h + 4], radius=16, fill="#e2e8f0")
    draw.rounded_rectangle([x, y, x + w, y + h], radius=16, fill=fill, outline=border, width=bw)

    # Small BPMN task ring in top-left
    mx, my = x + 20, y + 18
    draw.ellipse([mx - 7, my - 7, mx + 7, my + 7], outline=border, width=2)
    draw.ellipse([mx - 2, my - 2, mx + 2, my + 2], fill=border)

    # AI tier pill badge in top-right (normative convention from docs/BPMN_SPEC.md)
    if ai_tier == "hybrid":
        bx2, by1 = x + w - 10, y + 8
        bx1, by2 = bx2 - 60, by1 + 24
        draw.rounded_rectangle([bx1, by1, bx2, by2], radius=12, fill="#ede9fe", outline="#7c3aed", width=2)
        draw.text(((bx1 + bx2) // 2, (by1 + by2) // 2), "AI+", fill="#5b21b6", font=_font(15, bold=True), anchor="mm")
    elif ai_tier == "ai":
        bx2, by1 = x + w - 10, y + 8
        bx1, by2 = bx2 - 52, by1 + 24
        draw.rounded_rectangle([bx1, by1, bx2, by2], radius=12, fill="#6d28d9", outline="#4c1d95", width=2)
        draw.text(((bx1 + bx2) // 2, (by1 + by2) // 2), "AI", fill="#ffffff", font=_font(15, bold=True), anchor="mm")

    cx = x + w // 2
    draw.text((cx, y + h // 2 + 2), title, fill="#0f172a", font=_font(19, bold=True), anchor="mm")
    draw.text((cx, y + h // 2 + 27), subtitle, fill="#475569", font=_font(15, bold=False), anchor="mm")
    return (x, y, x + w, y + h)


def draw_vertical_pool_label(img: Image.Image, x: int, y: int, w: int, h: int, text: str, bg: str) -> None:
    draw = ImageDraw.Draw(img)
    draw.rectangle([x, y, x + w, y + h], fill=bg)
    txt_img = Image.new("RGBA", (h, w), (0, 0, 0, 0))
    td = ImageDraw.Draw(txt_img)
    f_size = 19 if len(text) > 40 else 21
    td.text((h // 2, w // 2), text, fill="#ffffff", font=_font(f_size, bold=True), anchor="mm")
    rot = txt_img.rotate(90, expand=True)
    img.paste(rot, (x, y), rot)


def generate(out_path: Path) -> None:
    img = Image.new("RGB", (W, H), "#ffffff")
    draw = ImageDraw.Draw(img)

    # ── Top Header Banner ───────────────────────────────────────────────────
    draw.rounded_rectangle([40, 28, W - 40, 152], radius=18, fill="#0f172a")
    draw.text((82, 68), "ALS-Agent-Team — BPMN 2.0 System & Agent Process Diagram", fill="#ffffff", font=_font(40, bold=True), anchor="lm")
    draw.text(
        (82, 118),
        "12 Autonomous Agents · Pool 1: Weekly Central Research (6) · Pool 2: Daily News Monitor (1) · Pool 3: Local Personal pALS Environment (5) · AI Task Convention (BPMN_SPEC.md)",
        fill="#cbd5e1",
        font=_font(21, bold=False),
        anchor="lm",
    )

    # Layout constants
    LEFT = 40
    POOL_W = 58
    LANE_HDR_W = 352
    CONTENT_X = LEFT + POOL_W + LANE_HDR_W
    RIGHT = W - 40

    # ── POOL 1: CENTRAL WEEKLY (6 lanes) ────────────────────────────────────
    p1_y = 182
    p1_lane_h = 122
    p1_lanes = [
        ("1. ALS Causes", "Probable Causes Researcher", "#f0fdfa"),
        ("2. ALS Reversals", "HealingALS Directory Analyst", "#f8fafc"),
        ("3. Promising Treatments", "Dr. Bedlack & Trials Analyst", "#eff6ff"),
        ("4. Correlation Analysis", "3-Source Synthesis Specialist", "#faf5ff"),
        ("5. Practical Suggestions", "Layman Guidance Editor", "#f8fafc"),
        ("6. Web Presentation", "GitHub Pages Publisher", "#ffffff"),
    ]
    p1_h = p1_lane_h * len(p1_lanes)
    draw.rectangle([LEFT, p1_y, RIGHT, p1_y + p1_h], outline="#94a3b8", width=2)
    draw_vertical_pool_label(img, LEFT, p1_y, POOL_W, p1_h, "POOL 1 · CENTRAL WEEKLY (central/agents/)", "#0f172a")

    for i, (lname, lsub, lbg) in enumerate(p1_lanes):
        ly = p1_y + i * p1_lane_h
        draw.rectangle([LEFT + POOL_W, ly, RIGHT, ly + p1_lane_h], fill=lbg, outline="#cbd5e1", width=1)
        draw.rectangle([LEFT + POOL_W, ly, CONTENT_X, ly + p1_lane_h], fill="#ffffff", outline="#cbd5e1", width=1)
        draw.text((LEFT + POOL_W + 18, ly + 42), lname, fill="#0f172a", font=_font(21, bold=True), anchor="lm")
        draw.text((LEFT + POOL_W + 18, ly + 72), lsub, fill="#64748b", font=_font(16), anchor="lm")

    # Pool 1 Lane 1
    y1 = p1_y + p1_lane_h // 2
    draw_timer_event(draw, 526, y1 - 8, ["Mon 04:43 UTC", "(or Manual)"])
    t1 = draw_task(draw, 655, y1 - 44, 455, 88, "1/6 Research Probable ALS Causes", "Web (DDGS), PubMed & Europe PMC", accent="#0f766e")
    draw_artifact(draw, 1245, y1 - 8, "als_causes.json", "#0f766e")
    draw_arrow(draw, [(556, y1 - 8), (655, y1 - 8)])
    draw_arrow(draw, [(t1[2], y1 - 8), (1216, y1 - 8)], color="#0f766e", dashed=True)

    # Pool 1 Lane 2
    y2 = p1_y + p1_lane_h + p1_lane_h // 2
    t2a = draw_task(draw, 655, y2 - 44, 425, 88, "2/6 Fetch HealingALS Directory", "Individuals + Dr. Bedlack Cross-Ref", accent="#0f766e")
    t2b = draw_task(draw, 1140, y2 - 44, 405, 88, "Extract Recovery Approaches", "Web Lookup or Mark Unknown", accent="#0f766e")
    draw_artifact(draw, 1670, y2 - 8, "als_reversals.json", "#0f766e")
    draw_arrow(draw, [(882, t1[3]), (882, t2a[1])])
    draw_arrow(draw, [(t2a[2], y2), (t2b[0], y2)])
    draw_arrow(draw, [(t2b[2], y2 - 8), (1642, y2 - 8)], color="#0f766e", dashed=True)

    # Pool 1 Lane 3
    y3 = p1_y + 2 * p1_lane_h + p1_lane_h // 2
    t3 = draw_task(draw, 655, y3 - 44, 515, 88, "3/6 Research Promising Treatments", "ST.A.R. / R.O.A.R., ALSUntangled, Trials", accent="#1d4ed8")
    draw_artifact(draw, 1310, y3 - 8, "promising_treatments.json", "#1d4ed8")
    draw_arrow(draw, [(882, t2a[3]), (882, t3[1])])
    draw_arrow(draw, [(t3[2], y3 - 8), (1282, y3 - 8)], color="#1d4ed8", dashed=True)

    # Pool 1 Lane 4
    y4 = p1_y + 3 * p1_lane_h + p1_lane_h // 2
    t4 = draw_task(draw, 1635, y4 - 44, 505, 88, "4/6 Correlate All 3 Sources", "Top-10 Plausibility Ranking (No Invention)", accent="#6d28d9")
    draw_artifact(draw, 2280, y4 - 8, "correlation_analysis.json", "#6d28d9")
    draw_arrow(draw, [(t4[2], y4 - 8), (2252, y4 - 8)], color="#6d28d9", dashed=True)
    # Data inputs into 4/6
    draw_arrow(draw, [(1273, y1 - 8), (1855, y1 - 8), (1855, t4[1])], color="#64748b", dashed=True)
    draw_arrow(draw, [(1698, y2 - 8), (1888, y2 - 8), (1888, t4[1])], color="#64748b", dashed=True)
    draw_arrow(draw, [(1338, y3 - 8), (1922, y3 - 8), (1922, t4[1])], color="#64748b", dashed=True)

    # Pool 1 Lane 5
    y5 = p1_y + 4 * p1_lane_h + p1_lane_h // 2
    t5 = draw_task(draw, 705, y5 - 44, 535, 88, "5/6 Generate 5 Practical Pointers", "HealingALS Frequency First, Then Clinical Strength", accent="#6d28d9")
    draw_artifact(draw, 1380, y5 - 8, "practical_suggestions.json", "#6d28d9")
    gw5 = (1660, y5)
    draw_gateway(draw, gw5[0], gw5[1], "All 5 JSONs valid?")
    draw_abort_event(draw, 1955, y5, "Abort Publish")
    draw_arrow(draw, [(1635, y4 + 14), (1635, y4 + 54), (972, y4 + 54), (972, t5[1])])
    draw_arrow(draw, [(t5[2], y5 - 8), (1352, y5 - 8)], color="#6d28d9", dashed=True)
    draw_arrow(draw, [(1408, y5), (gw5[0] - 32, y5)], color="#6d28d9", dashed=True)
    draw_arrow(draw, [(gw5[0] + 32, y5), (1928, y5)], color="#be123c")
    draw.text((1795, y5 - 16), "No", fill="#be123c", font=_font(17, bold=True), anchor="mm")

    # Pool 1 Lane 6
    y6 = p1_y + 5 * p1_lane_h + p1_lane_h // 2
    t6a = draw_task(draw, 705, y6 - 44, 535, 88, "6/6 Render 7-Page HTML5 Site", "index, pointers, causes, reversals, treatments...", accent="#0f172a")
    gw6 = (1415, y6)
    draw_gateway(draw, gw6[0], gw6[1], "HTML changed?")
    t6b = draw_task(draw, 1835, y6 - 44, 475, 88, "Rebase & Push to GitHub Pages", "docs/*.html + GoatCounter Analytics", accent="#0f172a")
    draw_end_event(draw, 2545, y6 - 8, ["Weekly Site Live", "(GitHub Pages)"], "#0f766e")
    draw_arrow(draw, [(gw5[0], gw5[1] + 32), (gw5[0], y5 + 56), (972, y5 + 56), (972, t6a[1])])
    draw.text((gw5[0] + 28, gw5[1] + 44), "Yes", fill="#0f766e", font=_font(17, bold=True), anchor="lm")
    draw_arrow(draw, [(t6a[2], y6), (gw6[0] - 32, y6)])
    draw_arrow(draw, [(gw6[0] + 32, y6), (t6b[0], y6)])
    draw.text((1625, y6 - 16), "Yes", fill="#0f766e", font=_font(17, bold=True), anchor="mm")
    draw_arrow(draw, [(t6b[2], y6 - 8), (2516, y6 - 8)])

    # ── POOL 2: DAILY NEWS MONITOR (1 lane) ─────────────────────────────────
    p2_y = p1_y + p1_h + 26
    p2_h = 136
    draw.rectangle([LEFT, p2_y, RIGHT, p2_y + p2_h], fill="#fffbeb", outline="#f59e0b", width=2)
    draw_vertical_pool_label(img, LEFT, p2_y, POOL_W, p2_h, "DAILY", "#c2410c")
    draw.rectangle([LEFT + POOL_W, p2_y, CONTENT_X, p2_y + p2_h], fill="#ffffff", outline="#cbd5e1", width=1)
    draw.text((LEFT + POOL_W + 18, p2_y + 48), "7. Latest ALS News", fill="#0f172a", font=_font(21, bold=True), anchor="lm")
    draw.text((LEFT + POOL_W + 18, p2_y + 78), "Independent Daily Monitor", fill="#64748b", font=_font(16), anchor="lm")

    yn = p2_y + p2_h // 2
    draw_timer_event(draw, 526, yn - 8, ["Daily 05:17 UTC", "(or Manual)"])
    tn1 = draw_task(draw, 655, yn - 44, 445, 88, "1-Minute Live Web Surf", "RSS, PubMed, Trials, News & Community", accent="#c2410c")
    tn2 = draw_task(draw, 1165, yn - 44, 455, 88, "Filter 30d & Label Sources", "20–25 Items: Curated vs. Community", accent="#c2410c")
    gwn = (1725, yn)
    draw_gateway(draw, gwn[0], gwn[1], "Items > 0?")
    tn3 = draw_task(draw, 1895, yn - 44, 430, 88, "Render & Push docs/news.html", "index.html Untouched", accent="#c2410c")
    draw_end_event(draw, 2545, yn - 8, ["Daily News Live", "(docs/news.html)"], "#0f766e")
    draw_arrow(draw, [(556, yn - 8), (655, yn - 8)])
    draw_arrow(draw, [(tn1[2], yn), (tn2[0], yn)])
    draw_arrow(draw, [(tn2[2], yn), (gwn[0] - 32, yn)])
    draw_arrow(draw, [(gwn[0] + 32, yn), (tn3[0], yn)])
    draw.text((1815, yn - 16), "Yes", fill="#0f766e", font=_font(17, bold=True), anchor="mm")
    draw_arrow(draw, [(tn3[2], yn - 8), (2516, yn - 8)])

    # ── POOL 3: PERSONAL pALS ENVIRONMENT (5 lanes) ─────────────────────────
    p3_y = p2_y + p2_h + 26
    p3_lane_h = 152
    p3_lanes = [
        ("1. Document Extraction", "personal_agent/agents/document_extraction", "#faf5ff"),
        ("2. Virtual Timeline", "personal_agent/agents/virtual_timeline", "#eff6ff"),
        ("3. Timeline Evaluation", "personal_agent/agents/timeline_evaluation", "#f0fdfa"),
        ("4. AI Synthesis (Opt.)", "personal_agent/agents/ai_synthesis", "#faf5ff"),
        ("5. ALS Dialogue (Tab 2)", "personal_agent/agents/als_dialogue", "#f8fafc"),
    ]
    p3_h = p3_lane_h * len(p3_lanes)
    draw.rectangle([LEFT, p3_y, RIGHT, p3_y + p3_h], outline="#7c3aed", width=2)
    draw_vertical_pool_label(img, LEFT, p3_y, POOL_W, p3_h, "POOL 3 · PERSONAL pALS ENVIRONMENT (Local & Privacy-First)", "#5b21b6")

    for i, (lname, lsub, lbg) in enumerate(p3_lanes):
        ly = p3_y + i * p3_lane_h
        draw.rectangle([LEFT + POOL_W, ly, RIGHT, ly + p3_lane_h], fill=lbg, outline="#cbd5e1", width=1)
        draw.rectangle([LEFT + POOL_W, ly, CONTENT_X, ly + p3_lane_h], fill="#ffffff", outline="#cbd5e1", width=1)
        draw.text((LEFT + POOL_W + 18, ly + 56), lname, fill="#0f172a", font=_font(21, bold=True), anchor="lm")
        draw.text((LEFT + POOL_W + 18, ly + 88), lsub, fill="#64748b", font=_font(14), anchor="lm")

    # Pool 3 Lane 1: Document Extraction (2 Hybrid AI+ tasks!)
    yp1 = p3_y + p3_lane_h // 2
    draw_user_start(draw, 526, yp1 - 12, ["pALS Tab 1", "Files / Folder / Drive"], "#6d28d9")
    gwp1 = (728, yp1 - 8)
    draw_gateway(draw, gwp1[0], gwp1[1], "Cached & !Force?")
    tp1a = draw_task(
        draw, 895, yp1 - 52, 510, 92,
        "Parse + Apply .json Ignore Sidecars",
        "PDF/Office/Drive (RO) · ignore & ignore_sections",
        accent="#6d28d9", ai_tier="hybrid",
    )
    tp1b = draw_task(
        draw, 1465, yp1 - 52, 540, 92,
        "Extract Lab Tables & Verify Genetics",
        "EU/US PDFs · Brochure Filter · Multilingual Genetics",
        accent="#6d28d9", ai_tier="hybrid",
    )
    draw_artifact(draw, 2135, yp1 - 12, "step1_documents/*.json", "#6d28d9")
    draw_artifact(draw, 2415, yp1 - 12, "file_manifest.json", "#64748b")
    draw_arrow(draw, [(556, yp1 - 8), (gwp1[0] - 32, yp1 - 8)])
    draw_arrow(draw, [(gwp1[0] + 32, yp1 - 8), (tp1a[0], yp1 - 8)])
    draw.text((826, yp1 - 24), "No / New", fill="#92400e", font=_font(16, bold=True), anchor="mm")
    draw_arrow(draw, [(tp1a[2], yp1 - 8), (tp1b[0], yp1 - 8)])
    draw_arrow(draw, [(tp1b[2], yp1 - 8), (2106, yp1 - 8)], color="#6d28d9", dashed=True)
    draw_arrow(draw, [(2164, yp1 - 8), (2386, yp1 - 8)], color="#64748b", dashed=True)
    # Cache bypass path
    draw_arrow(draw, [(gwp1[0], gwp1[1] + 32), (gwp1[0], yp1 + 58), (1680, yp1 + 58), (1680, tp1b[3])], color="#6d28d9")
    draw.text((1205, yp1 + 48), "Yes -> Reuse Cached Parsed Text (re-run extraction/filtering)", fill="#5b21b6", font=_font(15, bold=True), anchor="mm")

    # Pool 3 Lane 2: Virtual Timeline (Deterministic + Hybrid AI+)
    yp2 = p3_y + p3_lane_h + p3_lane_h // 2
    tp2a = draw_task(
        draw, 905, yp2 - 46, 520, 92,
        "Merge All Stage-1 JSONs Chronologically",
        "ALSFRS-R, Measurements, Treatments, Events",
        accent="#1d4ed8", ai_tier="deterministic",
    )
    tp2b = draw_task(
        draw, 1515, yp2 - 46, 520, 92,
        "Harmonize Biomarkers & Convert Units",
        "Multilingual Synonyms · SI Units · Reference Bounds",
        accent="#1d4ed8", ai_tier="hybrid",
    )
    draw_artifact(draw, 2205, yp2 - 10, "virtual_timeline.json", "#1d4ed8")
    draw_arrow(draw, [(2135, yp1 + 42), (2135, yp1 + 74), (1165, yp1 + 74), (1165, tp2a[1])], color="#6d28d9", dashed=True)
    draw_arrow(draw, [(tp2a[2], yp2), (tp2b[0], yp2)])
    draw_arrow(draw, [(tp2b[2], yp2 - 8), (2176, yp2 - 8)], color="#1d4ed8", dashed=True)

    # Pool 3 Lane 3: Timeline Evaluation (Deterministic)
    yp3 = p3_y + 2 * p3_lane_h + p3_lane_h // 2
    tp3a = draw_task(
        draw, 905, yp3 - 46, 520, 92,
        "Evaluate Trends & Spearman Correlations",
        "Rank Correlation (ρ) vs. ALSFRS-R · Ref-Range Scale",
        accent="#0f766e", ai_tier="deterministic",
    )
    tp3b = draw_task(
        draw, 1515, yp3 - 46, 520, 92,
        "Detect Co-Occurrences & Export CSV",
        "Separate Background Tx vs. Changes · Sheets CSV",
        accent="#0f766e", ai_tier="deterministic",
    )
    draw_artifact(draw, 2180, yp3 - 10, "timeline_evaluation.json", "#0f766e")
    draw_artifact(draw, 2445, yp3 - 10, "als_timeline_export.csv", "#0f766e")
    draw_arrow(draw, [(2205, yp2 + 44), (2205, yp2 + 72), (1165, yp2 + 72), (1165, tp3a[1])], color="#1d4ed8", dashed=True)
    draw_arrow(draw, [(tp3a[2], yp3), (tp3b[0], yp3)])
    draw_arrow(draw, [(tp3b[2], yp3 - 8), (2152, yp3 - 8)], color="#0f766e", dashed=True)
    draw_arrow(draw, [(2208, yp3 - 8), (2416, yp3 - 8)], color="#0f766e", dashed=True)

    # Pool 3 Lane 4: AI Synthesis (AI-Driven + Deterministic UI render)
    yp4 = p3_y + 3 * p3_lane_h + p3_lane_h // 2
    gwp4 = (965, yp4 - 6)
    draw_gateway(draw, gwp4[0], gwp4[1], "")
    draw.text((gwp4[0] - 42, gwp4[1]), "Gemini API Key?", fill="#92400e", font=_font(17, bold=True), anchor="rm")
    tp4a = draw_task(
        draw, 1145, yp4 - 50, 525, 92,
        "Bounded Gemini AI Synthesis",
        "gemini-3.5-flash-lite · Multilingual pALS Narrative",
        accent="#6d28d9", ai_tier="ai",
    )
    tp4b = draw_task(
        draw, 1795, yp4 - 50, 535, 92,
        "Render Local Tab 1 pALS Report",
        "Async Progress · Interactive Chart · Sticky Tabs",
        accent="#0f172a", ai_tier="deterministic",
    )
    draw_end_event(draw, 2560, yp4 - 8, ["Local Report Ready", "(127.0.0.1:8080)"], "#6d28d9")
    draw_arrow(draw, [(2180, yp3 + 44), (2180, yp3 + 70), (965, yp3 + 70), (965, gwp4[1] - 32)], color="#0f766e", dashed=True)
    draw_arrow(draw, [(gwp4[0] + 32, gwp4[1]), (tp4a[0], gwp4[1])])
    draw.text((1065, gwp4[1] - 16), "Yes", fill="#0f766e", font=_font(17, bold=True), anchor="mm")
    draw_arrow(draw, [(tp4a[2], gwp4[1]), (tp4b[0], gwp4[1])])
    draw_arrow(draw, [(tp4b[2], yp4 - 8), (2531, yp4 - 8)])
    # Fallback bypass
    draw_arrow(draw, [(gwp4[0], gwp4[1] + 32), (gwp4[0], yp4 + 58), (2060, yp4 + 58), (2060, tp4b[3])], color="#b45309")
    draw.text((1515, yp4 + 48), "No / Fallback -> Local Rule-Based Analysis Only", fill="#b45309", font=_font(16, bold=True), anchor="mm")

    # Pool 3 Lane 5: ALS Dialogue (Deterministic + AI-Driven + Deterministic)
    yp5 = p3_y + 4 * p3_lane_h + p3_lane_h // 2
    draw_user_start(draw, 526, yp5 - 12, ["pALS Tab 2", "Ask Question"], "#0f172a")
    tp5a = draw_task(
        draw, 675, yp5 - 46, 470, 92,
        "PII Sanitizer + Context Assembly",
        "Central JSONs + Live Web + Tab 1 Context",
        accent="#0f172a", ai_tier="deterministic",
    )
    tp5b = draw_task(
        draw, 1255, yp5 - 46, 515, 92,
        "Optional Gemini AI + Chat History",
        "Multilingual Q&A · Graceful Stub Fallback",
        accent="#6d28d9", ai_tier="ai",
    )
    tp5c = draw_task(
        draw, 1895, yp5 - 46, 445, 92,
        "Display Grounded Q&A Card",
        "Citations, Token/Cost Badge & Caveats",
        accent="#0f766e", ai_tier="deterministic",
    )
    draw_end_event(draw, 2560, yp5 - 10, ["pALS Answer", "(Strictly Local)"], "#0f766e")
    draw_arrow(draw, [(556, yp5 - 8), (tp5a[0], yp5 - 8)])
    draw_arrow(draw, [(tp5a[2], yp5), (tp5b[0], yp5)])
    draw_arrow(draw, [(tp5b[2], yp5), (tp5c[0], yp5)])
    draw_arrow(draw, [(tp5c[2], yp5 - 8), (2531, yp5 - 8)])

    # ── Cross-pool Read-Only Central Knowledge Lookup line ──────────────────
    bus_x = 2775
    draw_arrow(
        draw,
        [(2308, y4 - 8), (bus_x, y4 - 8), (bus_x, yp4 - 8), (2330, yp4 - 8)],
        color="#4f46e5",
        width=3,
        dashed=True,
    )
    # Vertical rotated label along the right privacy boundary
    lbl = "Read-Only Central Knowledge Lookup (central/output/*.json — Zero Private Egress)"
    l_img = Image.new("RGBA", (920, 40), (0, 0, 0, 0))
    ld = ImageDraw.Draw(l_img)
    ld.text((460, 20), lbl, fill="#3730a3", font=_font(18, bold=True), anchor="mm")
    l_rot = l_img.rotate(90, expand=True)
    img.paste(l_rot, (bus_x + 14, p2_y - 40), l_rot)

    # ── Bottom BPMN 2.0 + AI Task Convention Legend ─────────────────────────
    leg_y1, leg_y2 = 1978, 2124
    draw.rounded_rectangle([LEFT, leg_y1, RIGHT, leg_y2], radius=14, fill="#f8fafc", outline="#cbd5e1", width=2)

    # Row 1: Standard BPMN elements
    ry1 = leg_y1 + 42
    draw.text((76, ry1), "BPMN 2.0 LEGEND:", fill="#0f172a", font=_font(18, bold=True), anchor="lm")
    # Timer
    draw.ellipse([305, ry1 - 16, 337, ry1 + 16], fill="#ecfdf5", outline="#0f766e", width=3)
    draw.line([(321, ry1), (321, ry1 - 8)], fill="#0f766e", width=2)
    draw.line([(321, ry1), (328, ry1 + 4)], fill="#0f766e", width=2)
    draw.text((350, ry1), "Timer Start", fill="#334155", font=_font(17), anchor="lm")
    # User trigger
    draw.ellipse([510, ry1 - 16, 542, ry1 + 16], fill="#f5f3ff", outline="#6d28d9", width=3)
    draw.polygon([(522, ry1 - 7), (522, ry1 + 7), (533, ry1)], fill="#6d28d9")
    draw.text((555, ry1), "User Trigger (pALS)", fill="#334155", font=_font(17), anchor="lm")
    # Gateway
    gx = 815
    draw.polygon([(gx, ry1 - 17), (gx + 17, ry1), (gx, ry1 + 17), (gx - 17, ry1)], fill="#fffbeb", outline="#b45309", width=3)
    draw.text((845, ry1), "Exclusive Gateway", fill="#334155", font=_font(17), anchor="lm")
    # Data Artifact
    ax = 1095
    draw.rectangle([ax - 13, ry1 - 16, ax + 13, ry1 + 16], fill="#ffffff", outline="#0f766e", width=2)
    draw.text((1122, ry1), "JSON / CSV Artifact", fill="#334155", font=_font(17), anchor="lm")
    # Sequence Flow
    draw_arrow(draw, [(1370, ry1), (1440, ry1)], color="#475569", width=3)
    draw.text((1455, ry1), "Sequence Flow", fill="#334155", font=_font(17), anchor="lm")
    # Data Flow
    draw_arrow(draw, [(1655, ry1), (1725, ry1)], color="#4f46e5", width=3, dashed=True)
    draw.text((1740, ry1), "Data Flow", fill="#334155", font=_font(17), anchor="lm")
    # End Event
    draw.ellipse([1900, ry1 - 15, 1930, ry1 + 15], fill="#ecfdf5", outline="#0f766e", width=5)
    draw.text((1944, ry1), "End Event", fill="#334155", font=_font(17), anchor="lm")

    # Row 2: AI Task Visual Convention (Normative)
    ry2 = leg_y1 + 104
    draw.text((76, ry2), "AI TASK CONVENTION:", fill="#5b21b6", font=_font(18, bold=True), anchor="lm")

    # Tier 1: Deterministic
    draw.rounded_rectangle([320, ry2 - 22, 485, ry2 + 22], radius=10, fill="#ffffff", outline="#1d4ed8", width=3)
    draw.text((402, ry2), "Deterministic", fill="#0f172a", font=_font(16, bold=True), anchor="mm")
    draw.text((502, ry2), "No AI (100% rule-based / math / API)", fill="#334155", font=_font(16), anchor="lm")

    # Tier 2: Hybrid AI+
    draw.rounded_rectangle([940, ry2 - 22, 1145, ry2 + 22], radius=10, fill="#faf5ff", outline="#7c3aed", width=3)
    draw.text((1015, ry2), "Hybrid Task", fill="#0f172a", font=_font(16, bold=True), anchor="mm")
    draw.rounded_rectangle([1084, ry2 - 14, 1138, ry2 + 12], radius=12, fill="#ede9fe", outline="#7c3aed", width=2)
    draw.text((1111, ry2 - 1), "AI+", fill="#5b21b6", font=_font(14, bold=True), anchor="mm")
    draw.text((1162, ry2), "AI-Assisted + Automatic Local Fallback", fill="#334155", font=_font(16), anchor="lm")

    # Tier 3: AI Driven
    draw.rounded_rectangle([1620, ry2 - 22, 1815, ry2 + 22], radius=10, fill="#f3e8ff", outline="#6d28d9", width=4)
    draw.text((1695, ry2), "AI Task", fill="#0f172a", font=_font(16, bold=True), anchor="mm")
    draw.rounded_rectangle([1760, ry2 - 14, 1808, ry2 + 12], radius=12, fill="#6d28d9", outline="#4c1d95", width=2)
    draw.text((1784, ry2 - 1), "AI", fill="#ffffff", font=_font(14, bold=True), anchor="mm")
    draw.text((1832, ry2), "Primary Gemini AI (Optional, Gated by API Key)", fill="#334155", font=_font(16), anchor="lm")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG", optimize=True)
    print(f"Wrote {out_path} ({W}x{H})")


if __name__ == "__main__":
    generate(Path(__file__).resolve().parent / "bpmn_process.png")
