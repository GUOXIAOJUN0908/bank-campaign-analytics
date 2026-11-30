"""Report figures (static PNG, light theme). Colours follow a validated colour-blind-safe palette:
series 1 blue, series 2 orange; ink, grid and axis greys are kept recessive."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

BLUE, ORANGE = "#2a78d6", "#eb6834"
INK, INK_2, MUTED = "#0b0b0b", "#52514e", "#898781"
GRID, AXIS, SURFACE = "#e1e0d9", "#c3c2b7", "#fcfcfb"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "text.color": INK, "axes.labelcolor": INK_2,
    "axes.edgecolor": AXIS, "axes.linewidth": 0.8, "xtick.color": MUTED, "ytick.color": INK_2,
    "xtick.labelsize": 9, "ytick.labelsize": 10, "figure.facecolor": SURFACE, "axes.facecolor": SURFACE,
    "savefig.facecolor": SURFACE, "svg.hashsalt": "campaign", "axes.spines.top": False, "axes.spines.right": False,
})


def _title(fig, title: str):
    # Figure-level title aligned to the left edge, so long category labels never push it off the canvas.
    fig.suptitle(title, x=0.015, y=0.985, ha="left", va="top", fontsize=12, fontweight="bold", color=INK)


def _finish(fig, ax, path: Path, title: str, note: str | None = None, grid_axis: str = "x"):
    _title(fig, title)
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    if note:
        fig.text(0.015, 0.01, note, fontsize=8.5, color=MUTED, ha="left", va="bottom")
    fig.tight_layout(rect=(0, 0.04 if note else 0, 1, 1))   # tight_layout already makes room for the suptitle
    fig.savefig(path, dpi=200, metadata={"Software": None})
    plt.close(fig)


def _pp(v):
    return f"{v * 100:+.1f} pp"


def uplift_ci(rows, path: Path, title: str, note: str | None = None):
    """Dot-and-interval chart of uplift (test minus control) for each row: [(label, uplift, low, high)]."""
    fig, ax = plt.subplots(figsize=(7.6, 0.62 * len(rows) + 1.5))
    ys = list(range(len(rows)))[::-1]
    lo_all = min(min(r[2] for r in rows) * 100, 0)
    hi_all = max(r[3] for r in rows) * 100
    label_x = hi_all + 1.5          # values sit in one right-hand column, clear of every interval
    ax.axvline(0, color=INK_2, linewidth=1)
    for y, (label, u, lo, hi) in zip(ys, rows):
        ax.plot([lo * 100, hi * 100], [y, y], color=BLUE, linewidth=2, solid_capstyle="round")
        ax.plot(u * 100, y, "o", color=BLUE, markersize=7, markeredgecolor=SURFACE, markeredgewidth=1.5)
        ax.text(label_x, y, _pp(u), va="center", ha="left", fontsize=9, color=INK_2)
    ax.set_yticks(ys, [r[0] for r in rows])
    ax.set_xlabel("Percentage points (dot = estimate, line = 95% CI)")
    ax.set_xlim(lo_all - 2, label_x + 5)
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    _finish(fig, ax, path, title, note)


def attribution_bars(df, path: Path):
    """Last-touch credited conversions vs incremental conversions, per campaign (horizontal bars)."""
    fig, ax = plt.subplots(figsize=(7.6, 4.2))
    labels = [f"{r.campaign_id} {r.campaign_name}" for r in df.itertuples()]
    ys = list(range(len(df)))[::-1]
    h = 0.36
    for y, r in zip(ys, df.itertuples()):
        ax.barh(y + h / 2, r.last_touch, height=h, color=BLUE, edgecolor=SURFACE, linewidth=1.5)
        ax.barh(y - h / 2, r.incremental, height=h, color=ORANGE, edgecolor=SURFACE, linewidth=1.5)
        ax.annotate(f"{r.last_touch:,.0f}", (max(r.last_touch, 0), y + h / 2), xytext=(4, 0),
                    textcoords="offset points", va="center", fontsize=8.5, color=INK_2)
        ax.annotate(f"{r.incremental:,.0f}", (max(r.incremental, 0), y - h / 2), xytext=(4, 0),
                    textcoords="offset points", va="center", fontsize=8.5, color=INK_2)
    ax.axvline(0, color=INK_2, linewidth=1)
    ax.set_yticks(ys, labels)
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.set_xlabel("Customers converted within 30 days")
    handles = [Patch(color=BLUE, label="Credited by last-touch attribution"),
               Patch(color=ORANGE, label="Incremental (test vs control)")]
    ax.legend(handles=handles, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, frameon=False, fontsize=9,
              handlelength=1.2, borderaxespad=0.2)
    ax.set_xlim(min(df.incremental.min() * 1.25, 0) - 10, df.last_touch.max() * 1.15)
    _finish(fig, ax, path, "Last-touch attribution vs what the campaigns caused")


def spend_slope(means: dict, path: Path):
    """Average 30-day card spend before and after the CMP04 contact, test vs control."""
    fig, ax = plt.subplots(figsize=(6.4, 4.2))
    xs = [0, 1]
    for group, color, label in (("test", BLUE, "Test (received the offer)"), ("control", ORANGE, "Control (held out)")):
        vals = [means[group]["spend_before"], means[group]["spend_after"]]
        ax.plot(xs, vals, color=color, linewidth=2, marker="o", markersize=7,
                markeredgecolor=SURFACE, markeredgewidth=1.5, label=label)
        # The two groups start close together, so their left-hand labels are nudged apart vertically.
        nudge = 8 if group == "test" else -8
        for x, v in zip(xs, vals):
            ax.annotate(f"SGD {v:,.0f}", (x, v), xytext=(10, 0) if x else (-10, nudge), textcoords="offset points",
                        va="center", ha="left" if x else "right", fontsize=9, color=INK_2)
    ax.set_xticks(xs, ["30 days before contact", "30 days from contact"])
    ax.set_xlim(-0.45, 1.45)
    ax.set_ylim(0, max(means["test"]["spend_after"], means["control"]["spend_after"]) * 1.2)
    ax.set_ylabel("Average card spend per customer (SGD)")
    ax.tick_params(axis="x", colors=INK_2, length=0)
    ax.legend(loc="upper left", frameon=False, fontsize=9)
    _finish(fig, ax, path, "CMP04 Dining Rewards: card spend before and after", grid_axis="y")
