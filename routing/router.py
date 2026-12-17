"""Portable reversal-risk model and budgeted batch analysis. Requires chess==1.11.2."""
import argparse
import csv
import json
import math
import statistics
import struct
import sys
from pathlib import Path

import chess

from collect import Engine


def features(fen, shallow):
    """Everything here must be available from a single 4k evaluation."""
    board = chess.Board(fen)
    history = shallow["history"]
    best = shallow["best"]
    moves = [r[4][0] for r in history]
    scores = [max(-1200, min(1200, r[3])) for r in history]
    streak = 0
    for m in reversed(moves):
        if m != best:
            break
        streak += 1
    move = board.parse_uci(best)
    legal = list(board.legal_moves)
    material = [sum(v * len(board.pieces(t, side)) for t, v in
                    zip(range(1, 6), (1, 3, 3, 5, 9))) for side in (board.turn, not board.turn)]
    d, sel, nodes, _, pv, bound = history[-1]
    prev = history[-2] if len(history) > 1 else history[0]
    overlap = 0
    for x, y in zip(pv, prev[4]):
        if x != y:
            break
        overlap += 1
    f = dict(
        streak=streak, streak_ratio=streak/len(moves),
        changes=sum(a != b for a, b in zip(moves, moves[1:])),
        leaders=len(set(moves)), support=moves.count(best)/len(moves),
        depth=d, selective_depth=sel, extension=sel-d, final_bound=bound,
        final_effort=(nodes-prev[2])/nodes, pv_overlap=overlap, pv_length=len(pv),
        cp=scores[-1], magnitude=abs(scores[-1]), score_trend=scores[-1]-scores[0],
        drift=abs(scores[-1]-scores[0]), volatility=statistics.pstdev(scores),
        mobility=len(legal), captures=sum(map(board.is_capture, legal)),
        check=int(board.is_check()), capture=int(board.is_capture(move)),
        gives_check=int(board.gives_check(move)), piece=board.piece_type_at(move.from_square),
        material=sum(material), imbalance=material[0]-material[1],
        pawns=len(board.pieces(chess.PAWN, True))+len(board.pieces(chess.PAWN, False)),
        pieces=len(board.piece_map()), can_castle=int(board.has_castling_rights(board.turn)),
        promotion=int(bool(move.promotion)), in_danger=int(board.is_attacked_by(not board.turn, move.to_square)))
    for n in (2, 3, 5):
        recent = scores[-n:]
        f[f"range{n}"] = max(recent)-min(recent)
        f[f"delta{n}"] = scores[-1]-recent[0]
        f[f"distinct{n}"] = len(set(moves[-n:]))
        f[f"support{n}"] = moves[-n:].count(best)
        f[f"work{n}"] = history[max(0, len(history)-n)][2]/nodes
    return f


def risk(model, inputs):
    """Score a JSON tree ensemble, without pickle or a machine learning runtime."""
    inputs = {k: struct.unpack("f", struct.pack("f", v))[0] for k, v in inputs.items()}
    z = model["prior"]
    for tree in model["trees"]:
        k = 0
        while tree[k][0] is not None:
            name, threshold, left, right = tree[k]
            k = left if inputs[name] <= threshold else right
        z += tree[k][1]
    logit = model["intercept"] + model["slope"] * z
    return 1 / (1 + math.exp(-logit))


def route(probabilities, count):
    if not 0 <= count <= len(probabilities):
        raise ValueError("Invalid reanalysis count")
    return set(sorted(range(len(probabilities)), key=lambda i: -probabilities[i])[:count])


def analyze(client, fens, model, budget, skip_fifth=False):
    rows = []
    for fen in fens:
        shallow = client.search(fen, 4000)
        p = risk(model, features(fen, shallow))
        rows.append(dict(fen=fen, risk=p, first=shallow["best"], best=shallow["best"],
                         nodes=shallow["nodes"], second_pass=0))
    count = len(rows) - len(rows)//5 if skip_fifth else len(rows)//2
    selected = route([r["risk"] for r in rows], count)
    for i in sorted(selected):
        row = rows[i]
        deep = client.search(row["fen"], budget)
        row.update(best=deep["best"], nodes=row["nodes"]+deep["nodes"], second_pass=budget)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Allocate more Stockfish nodes to unstable positions")
    parser.add_argument("engine", help="Unmodified Stockfish 84eda064 executable")
    parser.add_argument("positions", type=Path, help="One legal FEN per line")
    parser.add_argument("--model", type=Path, default=Path(__file__).with_name("model.json"))
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--fallback", action="store_true", help="Use 128k instead of 40k on high-risk half")
    modes.add_argument("--skip-fifth", action="store_true",
                       help="Keep the lowest-risk fifth at 4k and rerun the rest at 128k in batches of 60")
    args = parser.parse_args()
    model = json.loads(args.model.read_text())
    boards = [chess.Board(line.strip()) for line in args.positions.read_text().splitlines() if line.strip()]
    if not boards or any(not b.is_valid() or b.is_game_over() or b.legal_moves.count() < 3 for b in boards):
        parser.error("Expected legal nonterminal FENs with at least three choices")
    client = Engine(args.engine)
    try:
        fens = [b.fen() for b in boards]
        if args.skip_fifth:
            rows = []
            for start in range(0, len(fens), 60):
                rows.extend(analyze(client, fens[start:start+60], model, 128000, skip_fifth=True))
        else:
            rows = analyze(client, fens, model, 128000 if args.fallback else 40000)
    finally:
        client.close()
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
