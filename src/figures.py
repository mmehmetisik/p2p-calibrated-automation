"""Shared chart style, so every figure in the repository reads as one system.

Colours come from the dataviz reference palette (light mode): categorical slots in fixed order,
ink colours for all text, hairline grid. Slots 1-2 were checked with the palette validator:
all checks pass; orange is below 3:1 contrast on white, so every chart using it carries visible
labels.
"""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

SURFACE = "#ffffff"
INK = "#191919"
INK_2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
MUTED = "#c9c9c9"
SERIES = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")

plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["Segoe UI", "DejaVu Sans"],
        "axes.titlelocation": "left",
    }
)


def _base(figsize: tuple[float, float]):
    fig, ax = plt.subplots(figsize=figsize, facecolor=SURFACE)
    ax.set_facecolor(SURFACE)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(AXIS)
    ax.tick_params(colors=INK_2, labelsize=9, length=0)
    ax.grid(True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    return fig, ax


def _titles(ax, title: str, subtitle: str) -> None:
    ax.set_title(f"{title}\n", color=INK, fontsize=12, fontweight="semibold", loc="left")
    ax.text(0, 1.02, subtitle, transform=ax.transAxes, color=INK_2, fontsize=9, va="bottom")


def edge_bars(edges: pd.DataFrame, highlight_target: str, title: str, subtitle: str):
    """Horizontal bars of total waiting days per transition; transitions that end in
    `highlight_target` (time spent waiting for it) take the series colour, the rest stay muted."""
    labels = [f"{s} → {t}" for s, t in zip(edges["source"], edges["target"])]
    values = (edges["total_days"] / 1000).to_numpy()
    colors = [SERIES[0] if t == highlight_target else MUTED for t in edges["target"]]
    fig, ax = _base((8.5, 0.42 * len(labels) + 1.4))
    y = np.arange(len(labels))[::-1]
    ax.barh(y, values, color=colors, height=0.62)
    ax.set_yticks(y, labels, color=INK, fontsize=9)
    ax.grid(axis="y", visible=False)
    for yi, v in zip(y, values):
        ax.text(v + values.max() * 0.01, yi, f"{v:,.0f}k", va="center", color=INK_2, fontsize=8.5)
    ax.set_xlabel("Total waiting time, thousand days", color=INK_2, fontsize=9)
    ax.set_xlim(0, values.max() * 1.1)
    _titles(ax, title, subtitle)
    fig.tight_layout()
    return fig


def risk_coverage_plot(curves: dict, colors: dict, base_rate: float, targets: tuple, points: dict,
                       min_auto: int = 500, dots: str = "thresholds chosen on validation",
                       target_label_x: float = 99, legend_loc: str = "lower right"):
    """Share of invoices paid automatically (x) against the correction rate among them (y), one
    line per model on test; dots mark each model's operating point chosen on validation.

    points: {name: (coverage, risk, (dx, dy))} or with a fourth item, the label's alignment
    ("left" or "right"). The subtitle mentions dots only when there are some."""
    fig, ax = _base((8.2, 4.6))
    for name, rc in curves.items():
        rc = rc[rc["n_auto"] >= min_auto]
        ax.plot(rc["coverage"] * 100, rc["risk"] * 100, color=colors[name], linewidth=1.6, label=name)
    ax.axhline(base_rate * 100, color=MUTED, linewidth=1.2, linestyle="--")
    ax.text(99, base_rate * 100 + 0.12, f"No ranking: {base_rate:.1%} at any share", ha="right", color=INK_2, fontsize=8.5)
    for target in targets:
        ax.axhline(target * 100, color=AXIS, linewidth=0.8, linestyle=":")
        ax.text(target_label_x, target * 100 + 0.08, f"{target:.0%} target",
                ha="right" if target_label_x > 50 else "left", color=INK_2, fontsize=8.5)
    for name, (coverage, risk, offset, *align) in points.items():
        ax.plot([coverage * 100], [risk * 100], "o", color=colors[name], markersize=7,
                markeredgecolor=SURFACE, markeredgewidth=1.5, zorder=3)
        ax.annotate(f"{coverage:.0%} paid, {risk:.1%} corrected", (coverage * 100, risk * 100),
                    xytext=offset, textcoords="offset points", ha=align[0] if align else "left",
                    color=INK, fontsize=8.5)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, max(base_rate * 100 * 1.25, 5))
    ax.set_xlabel("Invoices paid automatically (%)", color=INK_2, fontsize=9)
    ax.set_ylabel("Needed a correction among them (%)", color=INK_2, fontsize=9)
    ax.legend(frameon=False, loc=legend_loc, fontsize=9, labelcolor=INK)
    subtitle =f"Test set. Invoices paid in order of lowest predicted risk; lines start at {min_auto} invoices."
    if points:
        subtitle += f" Dots: {dots}"
    _titles(ax, "How many invoices can be paid without a person?", subtitle)
    fig.tight_layout()
    return fig


def reliability_plot(tables: dict, colors: dict):
    """Mean predicted probability (x) against the observed rate (y) per equal-count bin, with 95%
    intervals; the diagonal is perfect calibration."""
    fig, ax = _base((6.4, 5.2))
    top = max(max(t["mean_predicted"].max(), t["high"].max()) for t in tables.values()) * 100 * 1.05
    ax.plot([0, top], [0, top], color=MUTED, linewidth=1.2, linestyle="--")
    ax.text(top * 0.97, top * 0.92, "perfect calibration", ha="right", color=INK_2, fontsize=8.5, rotation=0)
    for name, t in tables.items():
        x, y = t["mean_predicted"] * 100, t["observed"] * 100
        ax.vlines(x, t["low"] * 100, t["high"] * 100, color=colors[name], linewidth=1.0, alpha=0.7)
        ax.plot(x, y, "o", color=colors[name], markersize=6,
                markeredgecolor=SURFACE, markeredgewidth=1.0, label=name)
    ax.set_xlim(0, top)
    ax.set_ylim(0, top)
    ax.set_xlabel("Predicted probability of a correction (%)", color=INK_2, fontsize=9)
    ax.set_ylabel("Observed share needing a correction (%)", color=INK_2, fontsize=9)
    ax.legend(frameon=False, loc="upper left", fontsize=9, labelcolor=INK)
    _titles(ax, "Do the stated probabilities hold?", "Test set, up to 15 quantile bins (equal predictions kept together), 95% intervals")
    fig.tight_layout()
    return fig


def release_ecdf(removals: pd.DataFrame, max_days: int = 120):
    """Cumulative share of payment-block releases done within x days of the latest goods
    receipt, one line per kind of releaser; dots mark the medians."""
    fig, ax = _base((8, 4.4))
    groups = (("batch", "Batch job"), ("human", "Person"))
    for color, (key, label) in zip(SERIES, groups):
        days = np.sort(removals.loc[removals["by"] == key, "days_after_goods_receipt"].dropna().to_numpy())
        share = np.arange(1, len(days) + 1) / len(days) * 100
        ax.step(days, share, where="post", color=color, linewidth=1.6, label=f"{label} (n = {len(days):,})")
        median = float(np.median(days))
        ax.plot([median], [50], "o", color=color, markersize=7, markeredgecolor=SURFACE, markeredgewidth=1.5, zorder=3)
        # Short labels right of the dot, below the 50% line: clear of both curves.
        ax.annotate(f"{median:.1f} days", (median, 50), xytext=(8, -14), textcoords="offset points", color=INK, fontsize=9)
    ax.set_xlim(0, max_days)
    ax.set_ylim(0, 100)
    ax.set_xlabel("Days from the latest goods receipt to the block release", color=INK_2, fontsize=9)
    ax.set_ylabel("Releases done (%)", color=INK_2, fontsize=9)
    ax.legend(frameon=False, loc="lower right", fontsize=9, labelcolor=INK)
    # A release with no goods receipt before it has no delay to plot. Naming how many are left out
    # lets a reader square the legend's n with the release counts in the findings.
    missing = removals["days_after_goods_receipt"].isna().groupby(removals["by"]).sum()
    ax.text(0, -0.17, f"Not shown: {int(missing.sum()):,} releases with no goods receipt before them "
            f"({int(missing.get('human', 0)):,} by people, {int(missing.get('batch', 0)):,} by batch jobs)",
            transform=ax.transAxes, color=INK_2, fontsize=8, va="top")
    _titles(
        ax,
        "Blocks released by people wait weeks after the goods arrive",
        "Share of payment-block releases done within x days of the latest goods receipt. Dots mark the medians",
    )
    fig.tight_layout()
    return fig
