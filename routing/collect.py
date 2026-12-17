"""Deterministic position split and independent UCI searches for experiment 2."""
import hashlib
import io
import json
import random
import subprocess
import sys
import urllib.request
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import chess

REV = "37751b08db745aa02babfa74056dd1168b9da803"
SOURCES = ("popularpos_lichess_v3", "closedpos", "endgames")
BUDGETS = (4000, 24000, 40000, 128000)


def key(board):
    return min(" ".join(b.fen().split()[:4]) for b in (board, board.mirror()))


def positions():
    seen = set()
    for line in Path("lab/openings.txt").read_text().splitlines():
        b = chess.Board()
        for san in line.split():
            b.push_san(san)
        seen.add(key(b))
    rows = []
    for source in SOURCES:
        url = f"https://raw.githubusercontent.com/official-stockfish/books/{REV}/{source}.epd.zip"
        with urllib.request.urlopen(url, timeout=90) as response:
            data = response.read()
        print(source, hashlib.sha256(data).hexdigest(), flush=True)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            name, = [p for p in archive.namelist() if p.endswith(".epd")]
            lines = archive.read(name).decode("utf-8-sig").splitlines()
        rng = random.Random(491)
        rng.shuffle(lines)
        n = 0
        for line in lines:
            if not line.strip() or line.startswith("#"):
                continue
            try:
                b = chess.Board(" ".join(line.split()[:4]) + " 0 1")
            except ValueError:
                continue
            if not b.is_valid() or b.is_game_over() or b.legal_moves.count() < 3 or key(b) in seen:
                continue
            seen.add(key(b))
            split = "train" if n < 800 else "calibration" if n < 1000 else "test"
            rows.append(dict(source=source, split=split, fen=b.fen(), index=n))
            n += 1
            if n == 1600:
                break
        assert n == 1600, (source, n)
    return rows


class Engine:
    def __init__(self, path):
        self.p = subprocess.Popen([str(path)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  text=True, bufsize=1)
        self.send("uci")
        list(self.read("uciok"))
        self.send("setoption name Threads value 1\nsetoption name Hash value 16")

    def send(self, value):
        print(value, file=self.p.stdin, flush=True)

    def read(self, stop):
        for line in self.p.stdout:
            line = line.strip()
            yield line
            if line.startswith(stop):
                return
        raise RuntimeError("Unexpected engine exit")

    def close(self):
        self.send("quit")
        self.p.wait(timeout=15)

    def search(self, fen, limit):
        self.send("ucinewgame\nisready")
        list(self.read("readyok"))
        self.send(f"position fen {fen}\ngo nodes {limit}")
        history = []
        for line in self.read("bestmove "):
            parts = line.split()
            if line.startswith("info depth ") and "pv" in parts and "nodes" in parts:
                def field(k):
                    return int(parts[parts.index(k) + 1])
                i = parts.index("score")
                score = int(parts[i+2])
                if parts[i+1] == "mate":
                    score = 10000 if score > 0 else -10000
                pv = parts[parts.index("pv")+1:]
                if pv:
                    history.append([field("depth"), field("seldepth"), field("nodes"),
                                    score, pv[:4], int("lowerbound" in parts or "upperbound" in parts)])
            if line.startswith("bestmove "):
                best = parts[1]
        chess.Board(fen).parse_uci(best)
        assert history and history[-1][2] > 0
        return dict(best=best, nodes=history[-1][2], score=history[-1][3],
                    **({"history": history} if limit == 4000 else {}))


def worker(job):
    shard, rows, path = job
    client = Engine(path)
    try:
        with Path(f"traces/shard-{shard}.jsonl").open("x") as dest:
            for i, row in enumerate(rows):
                for limit in BUDGETS:
                    row[str(limit)] = client.search(row["fen"], limit)
                print(json.dumps(row, separators=(",", ":")), file=dest, flush=True)
                if i % 100 == 0:
                    print(shard, i, flush=True)
    finally:
        client.close()


if __name__ == "__main__":
    data = positions()
    Path("traces").mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=3) as pool:
        list(pool.map(worker, [(i, data[i::3], sys.argv[1]) for i in range(3)]))
