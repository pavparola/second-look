"""Fit once, export the model, then score locked comparisons on the held-out set."""
import csv
import json
import math
import sys
from collections import Counter
from pathlib import Path

import chess
import numpy as np
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from collect import BUDGETS, SOURCES, key
from router import features, risk, route


def read_data(folder):
    files = sorted(folder.glob("shard-*.jsonl"))
    rows = [json.loads(line) for file in files for line in file.read_text().splitlines()]
    assert len(rows) == len({key(chess.Board(r["fen"])) for r in rows}) == 4800
    counts = Counter((r["source"], r["split"]) for r in rows)
    for src in SOURCES:
        assert [counts[src, s] for s in ("train", "calibration", "test")] == [800, 200, 600]
    for r in rows:
        b = chess.Board(r["fen"])
        for n in BUDGETS:
            b.parse_uci(r[str(n)]["best"])
        r["x"] = features(r["fen"], r["4000"])
        r["y"] = int(r["4000"]["best"] != r["128000"]["best"])
    return {s: [r for r in rows if r["split"] == s] for s in ("train", "calibration", "test")}


def fit(train, calibration):
    names = sorted(train[0]["x"])
    def matrix(part):
        return np.asarray([[r["x"][k] for k in names] for r in part]), np.array([r["y"] for r in part])
    x, y = matrix(train)
    z, target = matrix(calibration)
    clf = GradientBoostingClassifier(n_estimators=100, max_depth=2, learning_rate=.055,
                                     min_samples_leaf=35, random_state=491).fit(x, y)
    scores = clf.decision_function(z).reshape(-1, 1)
    cal = LogisticRegression(C=1.0, random_state=491).fit(scores, target)
    prior = float(y.mean())
    model = dict(prior=math.log(prior/(1-prior)), intercept=float(cal.intercept_[0]),
                 slope=float(cal.coef_[0, 0]), trees=[])
    for estimator in clf.estimators_[:, 0]:
        t = estimator.tree_
        nodes = []
        for i in range(t.node_count):
            if t.children_left[i] < 0:
                nodes.append([None, float(t.value[i, 0, 0] * clf.learning_rate)])
            else:
                nodes.append([names[t.feature[i]], float(t.threshold[i]),
                              int(t.children_left[i]), int(t.children_right[i])])
        model["trees"].append(nodes)
    model = json.loads(json.dumps(model))
    predicted = [risk(model, r["x"]) for r in calibration]
    np.testing.assert_allclose(predicted, cal.predict_proba(scores)[:, 1], atol=1e-10)
    # Regularize rare streaks with ten pseudo-observations at the training rate.
    streak = {}
    for k in range(9):
        group = [r["y"] for r in train if min(8, r["x"]["streak"]) == k]
        streak[k] = (sum(group)+10*prior)/(len(group)+10)
    return model, prior, streak


def interval(delta, source):
    rng = np.random.default_rng(491)
    result = np.zeros(10000)
    for src in SOURCES:
        v = delta[source == src]
        for block in range(0, len(result), 250):
            result[block:block+250] += rng.choice(v, (250, len(v))).sum(axis=1)
    return [float(delta.mean()), *np.quantile(result / len(delta), [.025, .975]).tolist()]


def evaluate(test, model, prior, streak, out):
    y = np.array([r["y"] for r in test])
    src = np.array([r["source"] for r in test])
    p = np.array([risk(model, r["x"]) for r in test])
    base = np.array([streak[min(8, r["x"]["streak"])] for r in test])
    n = len(test)
    assert n == 1800
    def mask(values):
        top = route(values, n//2)
        return np.array([i in top for i in range(n)])
    chosen = mask(p)
    simple = mask([-r["x"]["streak"] for r in test])
    matches = {k: np.array([r[str(k)]["best"] == r["128000"]["best"] for r in test], dtype=int)
               for k in BUDGETS}
    counts = {k: np.array([r[str(k)]["nodes"] for r in test]) for k in BUDGETS}
    report = {"n": n, "train_prior": prior, "streak_probabilities": streak,
              "reversals": int(y.sum()), "forecasts": {}, "policies": {}, "selective": {}, "by_source": {}}
    for name, forecast in (("constant", np.full(n, prior)), ("streak", base), ("model", p)):
        loss = (forecast-y)**2
        report["forecasts"][name] = dict(brier=float(loss.mean()), auc=float(roc_auc_score(y, forecast)),
                                          model_minus_baseline=interval((p-y)**2-loss, src))
    policies = dict(shallow=(matches[4000], counts[4000]), flat=(matches[24000], counts[24000]),
                    streak=(np.where(simple, matches[40000], matches[4000]), counts[4000]+simple*counts[40000]),
                    model=(np.where(chosen, matches[40000], matches[4000]), counts[4000]+chosen*counts[40000]),
                    fallback=(np.where(chosen, 1, matches[4000]), counts[4000]+chosen*counts[128000]),
                    reference=(matches[128000], counts[128000]))
    for name, (correct, spent) in policies.items():
        report["policies"][name] = dict(agreement=float(correct.mean()), matched=int(correct.sum()),
                                       actual_nodes=int(spent.sum()), minus_flat=interval(correct-matches[24000], src))
    report["model_minus_streak_agreement"] = interval(policies["model"][0]-policies["streak"][0], src)
    for k in (450, 900):
        # Reverse the tie order used for high risk so the halves are complementary.
        idx = np.argsort(-p, kind="stable")[-k:]
        report["selective"][k] = dict(agreement=float(matches[4000][idx].mean()),
                                      matched=int(matches[4000][idx].sum()), max_risk=float(p[idx].max()))
    for s in SOURCES:
        pick = src == s
        report["by_source"][s] = dict(reversal_rate=float(y[pick].mean()), risk=float(p[pick].mean()),
                                      auc=float(roc_auc_score(y[pick], p[pick])),
                                      routed=int(chosen[pick].sum()),
                                      agreement={k:float(val[0][pick].mean()) for k,val in policies.items()})
    with (out/"predictions.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["source","index","fen","risk","streak_risk","reversed","model_routed","streak_routed",
                    "move_4k","move_24k","move_40k","move_128k"])
        for i,r in enumerate(test):
            w.writerow([src[i], r["index"], r["fen"], p[i], base[i], y[i], int(chosen[i]), int(simple[i]),
                        *[r[str(k)]["best"] for k in BUDGETS]])
    return report


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Use Python without optimization")
    split = read_data(Path(sys.argv[1]))
    out = Path(sys.argv[2])
    out.mkdir(exist_ok=True)
    model, prior, streak = fit(split["train"], split["calibration"])
    (out/"model.json").write_text(json.dumps(model, separators=(",", ":"))+"\n")
    report = evaluate(split["test"], model, prior, streak, out)
    (out/"metrics.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report, indent=2))
