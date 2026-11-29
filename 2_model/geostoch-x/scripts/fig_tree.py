"""Schematic of the weather tree (3 branching points x 3 branches, two-week stages).

    python scripts/fig_tree.py      -> results/summary/final/fig_tree.png
"""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = Path(__file__).resolve().parents[1] / "results/summary/final"
INK, MUTED, LINE = "#1f1f1f", "#6b6b6b", "#9a9a9a"
NODE = "#2a78d6"
plt.rcParams.update({"font.family": "Arial", "font.size": 7.5})

fig, ax = plt.subplots(figsize=(3.3, 1.75))
ax.set_xlim(-.35, 3.75); ax.set_ylim(-.6, 27.6); ax.axis("off")
X = [0, 1.05, 2.1, 3.15]                    # stage positions
ys = [[13.0]]                                # node heights, stage by stage
for k in range(1, 4):
    n = 3 ** k
    ys.append([(i + .5) * 27 / n - .5 for i in range(n)])
for k in range(3):                           # edges, drawn under the nodes
    for i, y0 in enumerate(ys[k]):
        for j in range(3):
            y1 = ys[k + 1][3 * i + j]
            ax.plot([X[k], X[k + 1]], [y0, y1], color=LINE, lw=.6, solid_capstyle="butt", zorder=1)
size = [26, 16, 9, 3.5]
for k in range(4):
    ax.scatter([X[k]] * len(ys[k]), ys[k], s=size[k], color=NODE, zorder=2, linewidths=0)
lab = [("weeks 1–2", "1 node, π = 1"), ("weeks 3–4", "3 nodes, 1/3"), ("weeks 5–6", "9 nodes, 1/9"), ("weeks 7–8", "27 nodes, 1/27")]
for x, (a, b) in zip(X, lab):
    ax.text(x, 29.6, a, ha="center", va="bottom", color=INK, fontsize=7)
    ax.text(x, 27.9, b, ha="center", va="bottom", color=MUTED, fontsize=6.5)
ax.text(3.32, 13.0, "27 paths\nof 1,344 h", ha="left", va="center", color=INK, fontsize=7)
fig.savefig(OUT / "fig_tree.png", dpi=300, bbox_inches="tight")
print("saved", OUT / "fig_tree.png")
