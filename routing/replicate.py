"""Fresh-position, counterbalanced end-to-end replication of a fixed skip policy."""
import hashlib
import io
import itertools
import json
import random
import sys
import time
import urllib.request
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import chess
import numpy as np
from collect import Engine, SOURCES, REV, key
from router import features, risk, route


def batches():
    seen = set()
    for file in Path("evidence/reversals/traces").glob("shard-*.jsonl"):
        for line in file.read_text().splitlines():
            seen.add(key(chess.Board(json.loads(line)["fen"])))
    assert len(seen) == 4800
    for line in Path("lab/openings.txt").read_text().splitlines():
        board = chess.Board()
        for san in line.split():
            board.push_san(san)
        seen.add(key(board))
    rng = random.Random(1712)
    output = [[] for _ in range(30)]
    for source in SOURCES:
        url = f"https://raw.githubusercontent.com/official-stockfish/books/{REV}/{source}.epd.zip"
        with urllib.request.urlopen(url, timeout=90) as res:
            data = res.read()
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            name, = [f for f in archive.namelist() if f.endswith(".epd")]
            lines = archive.read(name).decode("utf-8-sig").splitlines()
        rng.shuffle(lines)
        n = 0
        for line in lines:
            try:
                b = chess.Board(" ".join(line.split()[:4])+" 0 1")
            except ValueError:
                continue
            if not b.is_valid() or b.is_game_over() or b.legal_moves.count() < 3 or key(b) in seen:
                continue
            seen.add(key(b))
            output[n//20].append({"source":source,"fen":b.fen()})
            n += 1
            if n == 600:
                break
        assert n == 600
    orders = list(itertools.permutations(["reference","flat","shortcut"]))*5
    rng.shuffle(orders)
    for batch in output:
        rng.shuffle(batch)
    return list(zip(range(30),orders,output))


def serve(engine, boards, model, arm):
    if arm != "shortcut":
        budget = 128000 if arm == "reference" else 106400
        return [engine.search(r["fen"],budget) for r in boards]
    results = []
    for r in boards:
        s = engine.search(r["fen"],4000)
        x = features(r["fen"],s)
        results.append(dict(risk=risk(model,x), streak=x["streak"], first=s["best"],
                            best=s["best"], nodes=s["nodes"], skipped=True))
    for i in sorted(route([r["risk"] for r in results],48)):
        d = engine.search(boards[i]["fen"],128000)
        row = results[i]
        row.update(best=d["best"],nodes=row["nodes"]+d["nodes"],skipped=False)
    return results


def collect(job):
    exe, tasks = job
    engine = Engine(exe)
    model = json.loads(Path("routing/model.json").read_text())
    try:
        engine.search(chess.STARTING_FEN,24000)
        for idx,order,boards in tasks:
            seconds = {}
            for arm in order:
                start = time.perf_counter()
                values = serve(engine,boards,model,arm)
                seconds[arm] = time.perf_counter()-start
                for r,v in zip(boards,values):
                    r[arm] = v
            batch = dict(order=order,seconds=seconds,rows=boards)
            Path(f"validation/batch-{idx:02}.json").write_text(json.dumps(batch)+"\n")
            print(idx,seconds,flush=True)
    finally:
        engine.close()


def summarize(folder):
    batches = [json.loads(f.read_text()) for f in sorted(folder.glob("batch-*.json"))]
    assert len(batches) == 30
    rng = np.random.default_rng(1712)
    indices = rng.integers(0,30,(10000,30))
    def interval(x, y):
        a, b = np.array(x),np.array(y)
        boot = a[indices].sum(axis=1)/b[indices].sum(axis=1)
        return [float(a.sum()/b.sum()), *np.quantile(boot,[.025,.975]).tolist()]
    def subtract(a,b):
        return np.array(a)-np.array(b)
    out = {}
    hits = {}
    times = {}
    boards = [b["rows"] for b in batches]
    assert all(len(b)==60 and sum(r["shortcut"]["skipped"] for r in b)==12 for b in boards)
    assert len({key(chess.Board(r["fen"])) for b in boards for r in b}) == 1800
    for arm in ("flat","shortcut","reference"):
        hits[arm] = [sum(r[arm]["best"]==r["reference"]["best"] for r in b) for b in boards]
        times[arm] = [b["seconds"][arm] for b in batches]
        out[arm] = dict(matched=sum(hits[arm]), agreement=interval(hits[arm],[60]*30),
                        nodes=sum(r[arm]["nodes"] for b in boards for r in b),seconds=sum(times[arm]))
    streak = []
    for b in boards:
        skipped = sorted(range(60),key=lambda i:-b[i]["shortcut"]["streak"])[:12]
        streak.append(48+sum(b[i]["shortcut"]["first"]==b[i]["reference"]["best"] for i in skipped))
    out["streak_simulated_matched"] = sum(streak)
    out["shortcut_minus_streak"] = interval(subtract(hits["shortcut"],streak),[60]*30)
    out["shortcut_minus_flat"] = interval(subtract(hits["shortcut"],hits["flat"]),[60]*30)
    out["time_saved_fraction"] = interval(subtract(times["reference"],times["shortcut"]),times["reference"])
    out["skipped_matched"] = sum(r["shortcut"]["skipped"] and r["shortcut"]["best"]==r["reference"]["best"]
                                 for b in boards for r in b)
    out["replay_misses"] = 1440-(sum(hits["shortcut"])-out["skipped_matched"])
    out["by_source"] = {s:dict(skipped=sum(r["shortcut"]["skipped"] for b in boards for r in b if r["source"]==s),
                              missed=sum(r["shortcut"]["best"]!=r["reference"]["best"]
                                         for b in boards for r in b if r["source"]==s)) for s in SOURCES}
    print(json.dumps(out,indent=2))
    return out


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Use Python without optimization")
    if sys.argv[1]=="report":
        summarize(Path(sys.argv[2]))
    else:
        data = batches()
        print("Frozen model",hashlib.sha256(Path("routing/model.json").read_bytes()).hexdigest())
        with ProcessPoolExecutor(max_workers=3) as pool:
            list(pool.map(collect,[(sys.argv[1],data[i::3]) for i in range(3)]))
        out = summarize(Path("validation"))
        Path("validation/metrics.json").write_text(json.dumps(out,indent=2)+"\n")
