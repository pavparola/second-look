"""Check split provenance, locked timing results and the public batch API."""
import itertools
import json
from collections import Counter
from pathlib import Path

import chess
from replicate import batches, summarize
from router import analyze, route


def verify(folder):
    published = json.loads((folder/"metrics.json").read_text())
    assert summarize(folder) == published
    orders = Counter()
    for idx, order, boards in batches():
        batch = json.loads((folder/f"batch-{idx:02}.json").read_text())
        assert list(order) == batch["order"]
        orders[order] += 1
        assert all(t > 0 for t in batch["seconds"].values())
        data = batch["rows"]
        selected = route([r["shortcut"]["risk"] for r in data],48)
        for i, (r, b) in enumerate(zip(data,boards,strict=True)):
            assert (r["source"],r["fen"]) == (b["source"],b["fen"])
            assert (i not in selected) == r["shortcut"]["skipped"]
            board = chess.Board(b["fen"])
            for arm in order:
                board.parse_uci(r[arm]["best"])
            if r["shortcut"]["skipped"]:
                assert r["shortcut"]["best"] == r["shortcut"]["first"]
    assert set(orders) == set(itertools.permutations(["shortcut","reference","flat"]))
    assert set(orders.values()) == {5}


def test_api():
    """Feed the CLI's policy recorded histories, verifying all three modes."""
    model = json.loads(Path("routing/model.json").read_text())
    assert model == json.loads(Path("evidence/reversals/report/model.json").read_text())
    rows = {}
    for file in sorted(Path("evidence/reversals/traces").glob("shard-*.jsonl")):
        for line in file.read_text().splitlines():
            record = json.loads(line)
            if record["split"] == "test":
                rows[record["fen"]] = record
    assert len(rows) == 1800
    class Replay:
        def search(self,fen,limit):
            return rows[fen][str(limit)]
    for budget, fifth, matched in [(40000,False,1382),(128000,False,1616),(128000,True,None)]:
        inputs = list(rows)
        step = 60 if fifth else len(inputs)
        values = []
        for i in range(0,len(inputs),step):
            values.extend(analyze(Replay(),inputs[i:i+step],model,budget,skip_fifth=fifth))
        assert sum(v["second_pass"] == budget for v in values) == (1440 if fifth else 900)
        if matched is not None:
            assert sum(v["best"]==rows[v["fen"]]["128000"]["best"] for v in values) == matched


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Use Python without optimization")
    test_api()
    verify(Path("evidence/validation"))
    print("Verified batch API, positions, order balance, legal moves, selection and aggregate results.")
