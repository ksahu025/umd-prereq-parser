"""Draw the learning-curve figure for the report from curve.csv.

    python -m prereq.eval.figs --curve experiments/results/curve.csv --out report/figs

One panel per model. The LoRA systems are lines over training size, with bars for the spread
over seeds. The rule parser and the few-shot prompt do not train, so they are flat reference
lines across the same range. It writes learning_curve.png and learning_curve.svg, and skips
the figure with a note on stderr while no system has a curve yet.

The blue and orange pair was checked with the palette validator (adjacent CVD separation
passes). Orange is under 3:1 against white, so every series also has a direct label, its own
marker shape and a legend entry, and the numbers are in curve.csv.
"""

from __future__ import annotations

import argparse
import csv
import math
import sys
from pathlib import Path

from matplotlib.figure import Figure
from matplotlib.lines import Line2D

INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
BLUE, ORANGE = "#257de0", "#f47230"

LABEL = {"regex": "Rule parser", "fewshot": "Few-shot", "lora": "LoRA", "lora_cd": "LoRA + grammar"}
CURVE_STYLE = {"lora": (BLUE, "o"), "lora_cd": (ORANGE, "s")}
REF_DASH = {"regex": (0, (5, 3)), "fewshot": (0, (1, 2.2))}
DEFAULT_DASH = (0, (4, 3))
YLABEL = {
    "valid": "Valid output (%)",
    "exact": "Exact match (%)",
    "equiv": "Equivalent to gold (%)",
    "agree": "Transcript agreement (%)",
}
METRICS = list(YLABEL)


def read_curve(path):
    """curve.csv rows with numbers parsed. Blank cells become nan."""
    rows = []
    with Path(path).open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            row = dict(r)
            row["n_train"] = int(r["n_train"])
            row["n_seeds"] = int(r["n_seeds"])
            row["n"] = int(r["n"])
            for k in (*METRICS, "equiv_sd"):
                row[k] = float(r[k]) if r.get(k) not in (None, "") else math.nan
            rows.append(row)
    return rows


def spread(values, gap, lo=0.0, hi=100.0):
    """Move label heights apart so that neighbours are at least `gap` apart."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    pos = [values[i] for i in order]
    for k in range(1, len(pos)):
        pos[k] = max(pos[k], pos[k - 1] + gap)
    if pos and pos[-1] > hi:
        pos[-1] = hi
        for k in range(len(pos) - 2, -1, -1):
            pos[k] = min(pos[k], pos[k + 1] - gap)
    out = [0.0] * len(values)
    for k, i in enumerate(order):
        out[i] = max(pos[k], lo)
    return out


def plan(rows):
    """Split rows into one panel per model: {model: {"curves": ..., "refs": ...}}.

    A system is a curve if it is one of the LoRA systems or was run at more than one training
    size. Everything else is a flat reference line, shown in its own model's panel, or in every
    panel when its model is not one of the curve models (the rule parser, for example).
    """
    sizes = {}
    for r in rows:
        sizes.setdefault(r["system"], set()).add(r["n_train"])

    def is_curve(r):
        return r["system"] in CURVE_STYLE or len(sizes[r["system"]]) > 1

    models = sorted({r["model"] for r in rows if is_curve(r) and r["n_train"] > 0})
    panels = {}
    for m in models:
        curves, refs = {}, {}
        for r in rows:
            if is_curve(r):
                if r["model"] == m and r["n_train"] > 0:
                    curves.setdefault(r["system"], []).append(r)
            elif r["model"] == m or r["model"] not in models:
                refs[(r["system"], r["model"])] = r
        for pts in curves.values():
            pts.sort(key=lambda r: r["n_train"])
        panels[m] = {"curves": curves, "refs": refs}
    return panels


def _name(system, model, refs):
    label = LABEL.get(system, system)
    if sum(1 for s, _ in refs if s == system) > 1:
        label += f" ({model})"
    return label


def _draw_panel(ax, model, panel, metric, first):
    xs_all = [r["n_train"] for pts in panel["curves"].values() for r in pts]
    lo, hi = min(xs_all), max(xs_all)
    span = math.log(hi / lo) if hi > lo else math.log(2)
    x_lo = lo / math.exp(0.08 * span)
    # Leave room inside the axes, to the right of the last point, for the direct labels.
    systems = [*panel["curves"], *(system for system, _ in panel["refs"])]
    longest = max((len(LABEL.get(s, s)) for s in systems), default=0)
    room_pt = 24 + 5.8 * longest
    axis_pt = ax.get_position().width * ax.figure.get_figwidth() * 72
    free = min(room_pt / axis_pt, 0.6)
    ax.set_xscale("log")
    ax.set_xlim(x_lo, x_lo * math.exp(math.log(hi / x_lo) / (1 - free)))
    ax.set_ylim(0, 104)
    ax.set_yticks(range(0, 101, 20))
    ax.set_xticks(sorted(set(xs_all)))
    ax.set_xticklabels([str(x) for x in sorted(set(xs_all))])
    ax.minorticks_off()
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GRID, linewidth=0.75)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.tick_params(axis="both", colors=AXIS, labelcolor=INK2, labelsize=8.5, length=3)
    ax.tick_params(axis="y", length=0)
    ax.set_xlabel("Training sentences (log scale)", color=INK2, fontsize=8.5)
    if first:
        ax.set_ylabel(YLABEL[metric], color=INK2, fontsize=8.5)
    ax.set_title(model, loc="left", color=INK, fontsize=10, fontweight="bold")

    # Nudge the curves apart sideways (3% each way) so that their bars do not hide each other.
    k = len(panel["curves"])
    dodge = {sys_: 1.03 ** (i - (k - 1) / 2) for i, sys_ in enumerate(panel["curves"])}
    ends = []  # (label, y at the right end)
    for (system, mdl), r in panel["refs"].items():
        y = 100 * r[metric]
        if math.isnan(y):
            continue
        ax.plot([lo, hi], [y, y], color=INK2, linewidth=1.25, zorder=2,
                linestyle=REF_DASH.get(system, DEFAULT_DASH), solid_capstyle="round")  # fmt: skip
        ends.append((_name(system, mdl, panel["refs"]), y))
    for system, pts in panel["curves"].items():
        color, marker = CURVE_STYLE.get(system, (INK2, "^"))
        xs = [r["n_train"] * dodge[system] for r in pts]
        ys = [100 * r[metric] for r in pts]
        sd = [100 * r["equiv_sd"] if metric == "equiv" else math.nan for r in pts]
        if any(not math.isnan(s) for s in sd):
            ax.errorbar(xs, ys, yerr=[0 if math.isnan(s) else s for s in sd], fmt="none",
                        ecolor=color, elinewidth=1, capsize=3, capthick=1, zorder=3)  # fmt: skip
        ax.plot(xs, ys, color=color, linewidth=1.5, marker=marker, markersize=6,
                markerfacecolor=color, markeredgecolor="white", markeredgewidth=1.2,
                solid_capstyle="round", solid_joinstyle="round", zorder=4)  # fmt: skip
        ends.append((LABEL.get(system, system), ys[-1]))

    fig = ax.figure
    height_pt = ax.get_position().height * fig.get_figheight() * 72
    heights = spread([y for _, y in ends], gap=100 * 11 / height_pt)
    label_x = hi * 1.03 ** ((k + 1) / 2)
    for (text, _), y in zip(ends, heights, strict=True):
        ax.annotate(text, xy=(label_x, y), xytext=(9, 0), textcoords="offset points",
                    va="center", ha="left", color=INK2, fontsize=8.5,
                    annotation_clip=False)  # fmt: skip


def _handles(panels):
    seen, out = set(), []
    for panel in panels.values():
        for (system, _), _r in panel["refs"].items():
            if system not in seen:
                seen.add(system)
                out.append(Line2D([], [], color=INK2, linewidth=1.25,
                                  linestyle=REF_DASH.get(system, DEFAULT_DASH),
                                  label=LABEL.get(system, system)))  # fmt: skip
        for system in panel["curves"]:
            if system not in seen:
                seen.add(system)
                color, marker = CURVE_STYLE.get(system, (INK2, "^"))
                out.append(Line2D([], [], color=color, linewidth=1.5, marker=marker, markersize=6,
                                  markeredgecolor="white",
                                  label=LABEL.get(system, system)))  # fmt: skip
    return out


def learning_curve(rows, metric="equiv"):
    """Build the figure. Returns None when no system has a curve."""
    if metric not in YLABEL:
        raise ValueError(f"metric must be one of {METRICS}")
    panels = plan(rows)
    if not panels:
        return None
    k = len(panels)
    width = max(3.7 * k + 0.9, 6.6)
    fig = Figure(figsize=(width, 3.7), dpi=200, facecolor="white")
    axes = fig.subplots(1, k, squeeze=False, sharey=True)[0]
    fig.subplots_adjust(left=0.75 / width, right=1 - 0.1 / width, top=0.83, bottom=0.27,
                        wspace=0.12)  # fmt: skip
    for i, (model, panel) in enumerate(panels.items()):
        _draw_panel(axes[i], model, panel, metric, first=i == 0)
    n = max((r["n"] for r in rows), default=0)
    seeds = max((r["n_seeds"] for r in rows), default=0)
    single = any(r["n_seeds"] == 1 and r["n_train"] > 0 for r in rows)
    if seeds <= 1:
        note = f"Test set, {n} sentences. Every point is one run (seed 0)."
    else:
        note = f"Test set, {n} sentences. Points with bars are means over {seeds} seeds"
        note += " (bar: one standard deviation)" if metric == "equiv" else ""
        note += "; points without bars are one run (seed 0)." if single else "."
    fig.text(0.02, 0.965, note, color=INK2, fontsize=8.5, va="top", ha="left")
    fig.legend(handles=_handles(panels), loc="lower center", ncol=4, frameon=False, fontsize=8.5,
               labelcolor=INK2, bbox_to_anchor=(0.5, 0.0), handlelength=2.6)  # fmt: skip
    return fig


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--curve", default="experiments/results/curve.csv")
    ap.add_argument("--out", default="report/figs")
    ap.add_argument("--metric", default="equiv", choices=METRICS)
    ap.add_argument("--formats", nargs="+", default=["png", "svg"])
    ap.add_argument(
        "--hide",
        nargs="*",
        default=[],
        metavar="MODEL",
        help="leave these model names out of the figure (they stay in curve.csv)",
    )
    args = ap.parse_args(argv)

    rows = [r for r in read_curve(args.curve) if r["model"] not in args.hide]
    fig = learning_curve(rows, args.metric)
    if fig is None:
        print("no LoRA runs in curve.csv yet, skipping the learning curve", file=sys.stderr)
        return 0
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for ext in args.formats:
        path = out / f"learning_curve.{ext}"
        fig.savefig(path, facecolor="white")
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
