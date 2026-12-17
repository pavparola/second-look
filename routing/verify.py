"""Rebuild every prediction from the shallow search only. Verify and graph outcomes."""
import csv
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from collect import positions
from router import risk, route, features


def validate(data, report):
    expected = {(r["source"],r["index"]): (r["split"],r["fen"]) for r in positions()}
    assert len(expected) == 4800
    model = json.loads((report/"model.json").read_text())
    metrics = json.loads((report/"metrics.json").read_text())
    rows = []
    for path in sorted(data.glob("shard-*.jsonl")):
        for line in path.read_text().splitlines():
            row = json.loads(line)
            assert expected.pop((row["source"],row["index"])) == (row["split"],row["fen"])
            if row["split"] == "test":
                rows.append(row)
    assert not expected and len(rows) == 1800
    with (report/"predictions.csv").open(newline="") as f:
        preds = list(csv.DictReader(f))
    assert len(preds) == len(rows)
    probabilities = []
    for row, pred in zip(rows, preds):
        assert row["fen"] == pred["fen"]
        shallow = row["4000"]
        p = risk(model, features(row["fen"], shallow))
        assert abs(p-float(pred["risk"])) < 1e-12
        probabilities.append(p)
        for limit in [4,24,40,128]:
            assert pred[f"move_{limit}k"] == row[str(limit*1000)]["best"]
    selected = route(probabilities, 900)
    assert selected == {i for i,r in enumerate(preds) if int(r["model_routed"])}
    outcomes = np.asarray([r["4000"]["best"] != r["128000"]["best"] for r in rows], int)
    assert int(outcomes.sum()) == metrics["reversals"]
    assert abs(np.mean((outcomes-probabilities)**2)-metrics["forecasts"]["model"]["brier"]) < 1e-12
    for policy in ("model", "streak", "flat", "fallback", "shallow"):
        hits = spent = 0
        for i, r in enumerate(rows):
            if policy == "flat":
                limit = "24000"
            elif policy == "shallow":
                limit = "4000"
            elif policy == "fallback":
                limit = "128000" if i in selected else "4000"
            else:
                limit = "40000" if int(preds[i][policy+"_routed"]) else "4000"
            spent += r[limit]["nodes"] + (r["4000"]["nodes"] if limit in ("40000","128000") else 0)
            hits += r[limit]["best"] == r["128000"]["best"]
        summary = metrics["policies"][policy]
        assert (hits,spent) == (summary["matched"],summary["actual_nodes"])
    print("Split, features, predictions, routing, totals and Brier score verified.")
    return np.asarray(probabilities), outcomes


def plot(p, y, dest):
    bins = np.array_split(np.argsort(p,kind="stable"),10)
    predicted = np.array([p[group].mean() for group in bins])
    actual = np.array([y[group].mean() for group in bins])
    ink, teal, muted = "#122e40", "#007363", "#415c6d"
    fig = plt.figure(figsize=(12,7.2), facecolor="#f6f7f3")
    def label(x,y0,s,size=12,color=ink,weight="normal",ha="left"):
        fig.text(x,y0,s,fontsize=size,color=color,fontweight=weight,ha=ha,va="center")
    label(.06,.927,"SECOND LOOK     /     OUT-OF-SAMPLE TEST     02",12,teal,"bold")
    label(.06,.828,"When will Stockfish change its mind?",26,ink,"bold")
    label(.06,.75,"1,800 unseen positions, ranked by predicted risk after a 4,000-node search",14,muted)
    ax = fig.add_axes([.085,.236,.86,.39],facecolor="none")
    xs = np.arange(10)
    top = min(1.0,max(.5,np.ceil(max(actual.max(),predicted.max())*10+1)/10))
    ax.set_ylim(0,top)
    ax.set_axisbelow(True)
    ax.grid(axis="y",color="#dce4e2")
    ax.set_xticks(xs,["Lowest"]+[str(i) for i in range(2,10)]+["Highest"])
    ticks = np.arange(0,top+.001,.2)
    ax.set_yticks(ticks,[f"{v:.0%}" for v in ticks])
    ax.tick_params(axis="both",length=0,labelsize=11,colors=muted,pad=7)
    ax.set_xlim(-.55,9.55)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.bar(xs,actual,width=.64,color=teal)
    ax.scatter(xs,predicted,s=78,facecolor=ink,edgecolor="#f6f7f3",linewidth=1.4,zorder=3)
    for i,v in enumerate(actual):
        ax.text(i,max(predicted[i],v)+.035*top,f"{v:.0%}",ha="center",va="bottom",
                fontsize=11,fontweight="bold",color=ink)
    label(.095,.665,"■  Actual move change at 128,000 nodes",12,teal,"bold")
    label(.56,.665,"●  Mean predicted probability",12,ink,"bold")
    label(.06,.124,"Each group contains 180 positions. A different move at greater depth can be equally good.",12,muted)
    label(.06,.058,"github.com/pavparola/second-look",12,teal,"bold")
    label(.944,.058,"Stockfish 84eda064   /   Single thread",11,muted,ha="right")
    fig.savefig(dest,dpi=150)
    print("Deciles:",list(zip(predicted.tolist(),actual.tolist())))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Use Python without optimization")
    plot(*validate(Path(sys.argv[1]),Path(sys.argv[2])),sys.argv[3])
