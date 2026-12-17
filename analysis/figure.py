"""Render the audited match summaries, including interval endpoints."""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from audit import audit

if not __debug__:
    raise RuntimeError("Use Python without optimization")
data = audit(Path(sys.argv[1]))
fig = plt.figure(figsize=(12, 7), facecolor="#f7f7f3")
ink, muted, accent = "#162e3c", "#465e6a", "#007460"
def label(x, y, s, size=12, color=ink, weight="normal", ha="left"):
    fig.text(x, y, s, fontsize=size, color=color, fontweight=weight, ha=ha, va="center")

label(.052, .925, "SECOND LOOK     /     CHESS ENGINE EXPERIMENT     01", 12, accent, "bold")
label(.052, .824, "Which move should Stockfish search second?", 24, ink, "bold")
label(.052, .747, "Score by matchup   •   32 openings played from both sides   •   20,000 nodes per move", 14, muted)
ax = fig.add_axes([.385, .244, .39, .39], facecolor="none")
ax.set(xlim=(20, 80), ylim=(-.5, 2.5))
ax.set_yticks([])
ax.set_xticks([20, 30, 40, 50, 60, 70, 80], [f"{x}%" for x in range(20, 81, 10)])
ax.tick_params(axis="x", colors=muted, length=0, labelsize=11, pad=7)
for spine in ax.spines.values():
    spine.set_visible(False)
ax.grid(axis="x", color="#dde3df", linewidth=.9)
ax.axvline(50, color="#647c85", lw=1.25, ls=(0, (4, 3)))
label(.052, .657, "MATCHUP", 10, muted, "bold")
label(.58, .657, "EVEN", 10, muted, "bold", "center")
label(.877, .657, "SCORE  /  W–D–L", 10, muted, "bold", "center")
names = [("Second Look vs. parent", "Primary comparison"),
         ("Placebo vs. parent", "Promote the next alternative"),
         ("Second Look vs. SF 19", "Includes upstream changes")]
for i, (row, (title, subtitle)) in enumerate(zip(data, names)):
    y = 2 - i
    f = .244 + (y + .5) * .13
    c = accent if i == 0 else ink
    lo, hi = [100*x for x in row["bootstrap95"]]
    score = 100 * row["score"]
    assert 20 <= lo <= score <= hi <= 80
    label(.052, f+.016, title, 14, c, "bold")
    label(.052, f-.021, subtitle, 11, muted)
    ax.plot([lo, hi], [y, y], color=c, lw=3, marker="|", ms=12, mew=2)
    ax.scatter([score], [y], s=135, color=c, edgecolor="#f7f7f3", zorder=3, linewidth=1.8)
    label(.877, f+.018, f"{score:.1f}%", 16, c, "bold", "center")
    label(.877, f-.023, " – ".join(map(str, row["wdl"])), 11, muted, ha="center")
label(.052, .124, "Bars show 95% bootstrap intervals over opening pairs. Small effects remain unresolved.", 12, muted)
label(.052, .061, "github.com/pavparola/second-look", 12, accent, "bold")
label(.946, .061, "Parent   /   Stockfish 84eda064", 11, muted, ha="right")
fig.savefig("pilot.png", dpi=150)
