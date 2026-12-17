"""Fixed-budget, color-reversed Stockfish experiment. Run from repository root."""
import argparse
import csv
import hashlib
import json
import random
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from statistics import mean

import chess
import chess.engine
import chess.pgn


BOOK = Path("lab/openings.txt")
NODES = 20_000
CAP = 320
PAIRS = 32
ARMS = {"primary": "control", "placebo": "control", "release": "stable"}


def openings():
    book = []
    for line in BOOK.read_text().splitlines():
        board = chess.Board()
        for san in line.split():
            board.push_san(san)
        assert board.is_valid() and not board.is_game_over()
        book.append(board)
    assert len(book) == PAIRS == len({b.fen() for b in book})
    return book


def engine(stack, target, **settings):
    exe = Path("build") / target / "src/stockfish"
    client = chess.engine.SimpleEngine.popen_uci(str(exe), timeout=40)
    stack.callback(client.quit)
    client.configure({"Threads": 1, "Hash": 32, **settings})
    return client


def paired_summary(scores):
    # Scores are in candidate points out of two, on a half-point grid.
    if len(scores) != PAIRS or any(s not in (0, .5, 1, 1.5, 2) for s in scores):
        raise ValueError("Invalid or incomplete set of pairs")
    rng = random.Random(1901)
    dist = sorted(sum(rng.choices(scores, k=PAIRS)) / (2 * PAIRS) for _ in range(10000))
    return {"score": mean(scores) / 2, "bootstrap95": [dist[249], dist[9749]],
            "pentanomial": [scores.count(i / 2) for i in range(5)]}


def play(a, b, start, color, arm, number):
    board = start.copy()
    token = object()  # new ucinewgame for each engine, preserve TT within a game
    spent = [0, 0]
    for ply in range(CAP):
        if board.is_game_over(claim_draw=True):
            break
        side = int(board.turn != color)
        reply = (a, b)[side].play(board, chess.engine.Limit(nodes=NODES),
                                  game=token, info=chess.engine.INFO_ALL)
        if reply.move not in board.legal_moves:
            raise RuntimeError(f"Illegal move {reply.move} at {board.fen()}")
        spent[side] += reply.info["nodes"]
        board.push(reply.move)
    outcome = board.outcome(claim_draw=True)
    game = chess.pgn.Game.from_board(board)
    names = ["Second Look" if arm != "placebo" else "Placebo", ARMS[arm]]
    result = outcome.result() if outcome else "1/2-1/2"
    reason = outcome.termination.name if outcome else "PLY_CAP"
    game.headers.update({"Event": arm, "Round": str(number), "Result": result,
                         "White": names[int(not color)], "Black": names[int(color)],
                         "Termination": reason, "OpeningPly": str(start.ply()),
                         "NodeLimit": str(NODES)})
    points = .5 if not outcome or outcome.winner is None else float(outcome.winner == color)
    return str(game), [number, "white" if color else "black", points, reason,
                       board.ply() - start.ply(), *spent]


def match(arm, book, out):
    rows, pairs = [], []
    with ExitStack() as stack:
        a = engine(stack, "candidate", **{"Second Look Placebo": arm == "placebo"})
        b = engine(stack, ARMS[arm])
        pgn = stack.enter_context((out / "games.pgn").open("w"))
        log = stack.enter_context((out / "games.csv").open("w", newline=""))
        writer = csv.writer(log)
        writer.writerow(["pair", "color", "points", "reason", "plies", "nodes_a", "nodes_b"])
        for i, start in enumerate(book, 1):
            for color in (chess.WHITE, chess.BLACK):
                record, row = play(a, b, start, color, arm, i)
                rows.append(row)
                print(record, file=pgn, end="\n\n", flush=True)
                writer.writerow(row)
                log.flush()
            pairs.append(rows[-2][2] + rows[-1][2])
            print(arm, "pair", i, "points", pairs[-1], flush=True)
    outcome = paired_summary(pairs)
    outcome.update(arm=arm, wdl=[sum(r[2] == x for r in rows) for x in (1, .5, 0)],
                   capped=sum(r[3] == "PLY_CAP" for r in rows), nodes=NODES,
                   total_nodes=[sum(r[k] for r in rows) for k in (5, 6)],
                   openings_sha256=hashlib.sha256(BOOK.read_bytes()).hexdigest())
    print(json.dumps(outcome, indent=2))
    (out / "summary.json").write_text(json.dumps(outcome, indent=2) + "\n")


def probe(book, out):
    with ExitStack() as stack:
        ref = engine(stack, "control")
        mod = engine(stack, "candidate")
        assert "Second Look" not in ref.options and mod.options["Second Look"].default
        def search(client, board, **opts):
            info = client.analyse(board, chess.engine.Limit(depth=12), game=object(), options=opts)
            return info["pv"][0].uci(), info["score"].relative.score(mate_score=100000), info["nodes"]
        traces = []
        with (out / "probe.csv").open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["id", "fen", *[f"{v}_{m}" for v in ("stock", "test", "placebo")
                                            for m in ("move", "cp", "nodes")]])
            for i, board in enumerate(book, 1):
                baseline = search(ref, board)
                assert baseline == search(mod, board, **{"Second Look": False}), i
                with mod.analysis(board, chess.engine.Limit(depth=12), game=object(),
                                  options={"Second Look Trace": True}) as stream:
                    for info in stream:
                        line = info.get("string", "")
                        if line.startswith("secondlook "):
                            traces.append([i, *line.split()[1:]])
                    end = stream.info
                    test = (end["pv"][0].uci(), end["score"].relative.score(mate_score=100000),
                            end["nodes"])
                placebo = search(mod, board, **{"Second Look Placebo": True})
                writer.writerow([i, board.fen(), *baseline, *test, *placebo])
        assert traces, "No challenger selected"
        with (out / "trace.csv").open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["id", "depth", "challenger", "winner"])
            writer.writerows(traces)
        board = chess.Board()
        legal = [board.parse_san(s) for s in ("e4", "d4", "c4")]
        result = mod.analyse(board, chess.engine.Limit(depth=11), game=object(), root_moves=legal)
        assert result["pv"][0] in legal
        def lines(client):
            return [(r["pv"][0], r["score"], r["nodes"]) for r in
                    client.analyse(board, chess.engine.Limit(depth=10), multipv=3, game=object())]
        assert lines(ref) == lines(mod)
        print("Parity, MultiPV and searchmoves checks passed.", len(traces), "selections.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("arm", choices=[*ARMS, "probe", "all"])
    args = parser.parse_args()
    book = openings()
    def run(arm):
        out = Path("results") / arm
        out.mkdir(parents=True, exist_ok=False)
        if arm == "probe":
            probe(book, out)
        else:
            match(arm, book, out)
    if args.arm == "all":
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(run, ["probe", *ARMS]))
    else:
        run(args.arm)
