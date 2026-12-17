"""Replay PGNs from the published pilot and reconcile each observation."""
import csv
import hashlib
import json
import random
import sys
from pathlib import Path
from statistics import mean, median

import chess
import chess.pgn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab.pilot import ARMS, BOOK, CAP, NODES, PAIRS, openings, paired_summary


def table(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def audit_match(root, arm, book):
    directory = root / arm
    rows = table(directory / "games.csv")
    assert len(rows) == PAIRS * 2
    outcomes = []
    with (directory / "games.pgn").open() as f:
        for i, row in enumerate(rows):
            g = chess.pgn.read_game(f)
            assert g and not g.errors
            h = g.headers
            color = "White" if i % 2 == 0 else "Black"
            assert h["Event"] == arm and int(h["NodeLimit"]) == NODES
            assert h["Round"] == row["pair"] == str(i // 2 + 1)
            assert row["color"] == color.lower()
            assert h[color] == ("Placebo" if arm == "placebo" else "Second Look")
            assert h["White" if color == "Black" else "Black"] == ARMS[arm]
            board = chess.Board()
            start = book[i // 2]
            assert int(h["OpeningPly"]) == start.ply()
            for move in g.mainline_moves():
                if board.ply() == start.ply():
                    assert board.move_stack == start.move_stack
                if board.ply() >= start.ply():
                    assert not board.is_game_over(claim_draw=True)
                assert move in board.legal_moves
                board.push(move)
            assert board.ply() - start.ply() == int(row["plies"]) <= CAP
            outcome = board.outcome(claim_draw=True)
            if outcome is None:
                assert int(row["plies"]) == CAP
            assert row["reason"] == h["Termination"] == (outcome.termination.name if outcome else "PLY_CAP")
            assert h["Result"] == (outcome.result() if outcome else "1/2-1/2")
            pts = .5 if not outcome or outcome.winner is None else float(outcome.winner == (color == "White"))
            assert pts == float(row["points"])
            outcomes.append(pts)
        assert chess.pgn.read_game(f) is None
    scores = [a + b for a, b in zip(outcomes[::2], outcomes[1::2])]
    summary = paired_summary(scores)
    summary.update(arm=arm, wdl=[outcomes.count(x) for x in (1, .5, 0)],
                   capped=sum(r["reason"] == "PLY_CAP" for r in rows), nodes=NODES,
                   total_nodes=[sum(int(r[k]) for r in rows) for k in ("nodes_a", "nodes_b")],
                   openings_sha256=hashlib.sha256(BOOK.read_bytes()).hexdigest())
    assert summary == json.loads((directory / "summary.json").read_text())
    print(arm, summary)
    return summary, scores


def audit(root):
    assert __debug__, "Do not run with -O"
    book = openings()
    matches = {arm: audit_match(root, arm, book) for arm in ARMS}
    # Exploratory contrast. Preserve the shared opening in both comparisons.
    differences = [(x-y) / 2 for x, y in zip(matches["primary"][1], matches["placebo"][1])]
    rng = random.Random(1901)
    bootstrap = sorted(sum(rng.choices(differences, k=PAIRS)) / PAIRS for _ in range(10000))
    print("Primary minus placebo score against parent, paired by opening:",
          mean(differences), bootstrap[249], bootstrap[9749])
    probe = table(root / "probe/probe.csv")
    traces = table(root / "probe/trace.csv")
    assert len(probe) == PAIRS
    for i, r in enumerate(probe):
        assert r["fen"] == book[i].fen() and int(r["id"]) == i + 1
        for name in ("stock", "test", "placebo"):
            book[i].parse_uci(r[name + "_move"])
    assert len({(r["id"], r["depth"]) for r in traces}) == len(traces) > 0
    for row in traces:
        assert 8 <= int(row["depth"]) <= 12
        for col in ("challenger", "winner"):
            book[int(row["id"])-1].parse_uci(row[col])
    print("Selections, selected moves finishing first, distinct positions:",
          len(traces), sum(r["winner"] == r["challenger"] for r in traces),
          len({r["id"] for r in traces}))
    for variant in ("test", "placebo"):
        ratios = [int(r[variant + "_nodes"]) / int(r["stock_nodes"]) for r in probe]
        print(variant, "move changes, median node ratio, total node ratio:",
              sum(r[variant + "_move"] != r["stock_move"] for r in probe), median(ratios),
              sum(int(r[variant + "_nodes"]) for r in probe) / sum(int(r["stock_nodes"]) for r in probe))
    return [m[0] for m in matches.values()]


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Use Python without optimization")
    audit(Path(sys.argv[1]))
