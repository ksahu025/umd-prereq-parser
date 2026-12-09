"""Write report/figs/pipeline.svg, Figure 1 of the report.

    python tools/make_pipeline_fig.py

A drawing of how the project fits together, so there are no results in it and nothing to
rebuild from experiments/preds. Change the layout here, not in the SVG.
"""

from pathlib import Path
from xml.sax.saxutils import escape

INK, MUTED, LINE = "#111827", "#4B5563", "#6B7280"
FILL, SYS_FILL, SYS_LINE = "#F1F1EF", "#E0E7FF", "#1E40AF"
W, H = 1260, 440

out = [
    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
    'role="img" aria-labelledby="t d" font-family="Helvetica, Arial, sans-serif">',
    "<title id=\"t\">Pipeline</title>",
    '<desc id="d">Catalog pages become 539 sentences with train, dev and test splits and gold '
    "labels. Four systems write formulas for the sentences. A scorer compares each prediction "
    "file with the gold labels. A demo app checks a student transcript against a formula."
    "</desc>",
    f'<rect width="{W}" height="{H}" fill="#FFFFFF"/>',
    '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
    f'orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{LINE}"/></marker></defs>',
]


def text(x, y, s, size=14, weight="400", fill=INK, anchor="start"):
    out.append(
        f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill}" '
        f'text-anchor="{anchor}">{escape(s)}</text>'
    )


def box(x, y, w, h, title, lines=(), fill=FILL, stroke=LINE, tag=None):
    out.append(
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}" '
        f'stroke="{stroke}" stroke-width="1.5"/>'
    )
    ty = y + 24
    tx = x + 14
    if tag:
        out.append(f'<circle cx="{x + 24}" cy="{y + 20}" r="11" fill="{SYS_LINE}"/>')
        text(x + 24, y + 25, tag, 13, "700", "#FFFFFF", "middle")
        tx = x + 46
    text(tx, ty, title, 15, "700")
    for i, s in enumerate(lines):
        text(tx, ty + 20 * (i + 1), s, 13, "400", MUTED)


def arrow(x1, y1, x2, y2, label=None, lx=None, ly=None):
    out.append(
        f'<path d="M{x1} {y1} L{x2} {y2}" stroke="{LINE}" stroke-width="1.5" fill="none" '
        'marker-end="url(#a)"/>'
    )
    if label:
        beside = lx is None and x1 == x2  # a caption on a vertical arrow sits beside it, not on it
        text(x1 + 8 if beside else (lx if lx is not None else (x1 + x2) / 2),
             ly if ly is not None else (y1 + y2) / 2 + (4 if beside else -6),
             label, 12, "400", MUTED, "start" if beside else "middle")


def line(x1, y1, x2, y2):
    out.append(f'<path d="M{x1} {y1} L{x2} {y2}" stroke="{LINE}" stroke-width="1.5" fill="none"/>')


# column headings
for x, s in ((20, "Data"), (270, "Four systems"), (660, "Predictions"), (850, "Scoring")):
    text(x, 22, s.upper(), 12, "700", MUTED)

# data column
box(20, 40, 190, 64, "UMD catalog", ["undergraduate course pages"])
box(
    20, 150, 190, 100, "539 sentences",
    ["259 train · 80 dev", "200 test, 80 from 4", "held-out departments"],
)
box(20, 296, 190, 76, "Gold labels", ["labelled by the team,", "100 sentences twice"])
arrow(115, 104, 115, 150, "scrape")
arrow(115, 250, 115, 296, "label")

# systems
systems = [
    ("1", "Rule parser", "hand-written rules, no training"),
    ("2", "Few-shot prompting", "Qwen2.5-Coder-1.5B, train labels as examples"),
    ("3", "LoRA fine-tuning", "adapter trained on the train labels"),
    ("4", "LoRA + constrained decoding", "same adapter, grammar limits the output"),
]
ys = [40, 130, 220, 310]
for (tag, name, sub), y in zip(systems, ys, strict=True):
    box(270, y, 340, 70, name, [sub], SYS_FILL, SYS_LINE, tag)

# sentences fan out to the four systems
line(210, 200, 240, 200)
line(240, 75, 240, 345)
for y in ys:
    arrow(240, y + 35, 270, y + 35)

# systems merge into predictions
for y in ys:
    line(610, y + 35, 635, y + 35)
line(635, 75, 635, 345)
arrow(635, 210, 660, 210)
box(660, 160, 166, 100, "Predictions", ["one JSONL file", "per run, named", "system__model__n__s"])

# demo
box(660, 310, 166, 70, "Demo app", ["executor checks a", "student transcript"])
arrow(743, 260, 743, 310)

# scorer
box(850, 120, 240, 180, "Scorer", [
    "valid and exact match",
    "equivalent (SAT solver)",
    "transcript agreement",
    "course-code precision, recall",
    "95% Wilson intervals",
])
arrow(826, 210, 850, 210)

# gold labels to the scorer, drawn along the bottom
line(115, 372, 115, 412)
line(115, 412, 970, 412)
arrow(970, 412, 970, 300, "gold", 1000, 360)

# results
box(1130, 150, 110, 120, "Results", ["tables,", "learning curve,", "error list"])
arrow(1090, 210, 1130, 210)

out.append("</svg>")
Path(__file__).resolve().parent.parent.joinpath("report/figs/pipeline.svg").write_text(
    "\n".join(out) + "\n", encoding="utf-8"
)
