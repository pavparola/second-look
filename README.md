# Second Look

**Can we predict when Stockfish will change its mind?** On 1,800 fresh positions, Second Look reproduced **98.83%** of a longer search’s first moves while using **16.9% fewer nodes** and **13.8% less measured service time**. The method is approximate and missed 21 moves. It targets faster batch analysis. Playing strength remains unproven.

[Run the model](routing/README.md) · [Frozen replication plan](https://github.com/pavparola/second-look/blob/cb37d92beb9a11dc8d3a4a6ec20425f95cf217c7/routing/REPLICATION.md) · [Raw batches](evidence/validation) · [Timing run](https://github.com/pavparola/second-look/actions/runs/49967506358)

## A shortcut for first-move analysis

A small model reads the first 4,000 nodes of a search. It estimates the probability that Stockfish will recommend a different move at 128,000 nodes. For every 60 boards, it accepts the 12 lowest-risk recommendations immediately and starts fresh 128k searches on the other 48. This is useful when the deliverable is a list of moves. Keep full analysis when you need deep scores, variations or guaranteed agreement.

| Service on 1,800 new boards | First moves matched | Nodes | Summed service time |
|---|---:|---:|---:|
| Full 128k reference | 1,800 by definition | 230.54M | 383.2 s |
| Uniform 106.4k | 1,712 (95.11%) | 191.64M | 316.2 s |
| **Second Look** | **1,779 (98.83%)** | **191.64M** | **330.3 s** |

At equal requested node budgets, the shortcut matched **67 more** reference moves than uniform search (+3.72 percentage points, 95% paired batch bootstrap interval +2.72 to +4.72). Uniform search was 14.2 seconds faster. Against the full reference the shortcut saved 52.9 seconds, or 13.8% (95% interval 6.3–20.8%). Times sum 30 batch durations across three concurrent workers on one hosted Linux runner. They include hash resets, communication, repeated work and model inference. They exclude startup and file I/O. They are hardware-specific and do not measure a single game's speed.

**Where the shortcut worked.** All 1,440 fresh full-budget reruns matched, as expected. On the 360 boards that actually skipped the long search, **339 matched (94.17%)**. Endgames supplied 291 of the skips. A simulated simple streak rule matched 1,774 overall, only five fewer. The interval for that difference includes zero. The data support selective search for reproducing this engine's output. They do not establish that machine learning is necessary or that the selected moves are objectively better.

| Position source | Boards | Skipped | Mismatches |
|---|---:|---:|---:|
| Popular Lichess positions | 600 | 31 | 2 |
| Closed positions | 600 | 38 | 7 |
| Endgames | 600 | 291 | 12 |

## How we found the signal

The model trained on 2,400 boards with 600 reserved for calibration. In a first test on another 1,800 boards, Stockfish changed its top move in only **1 of the lowest-risk 180** positions and **135 of the highest-risk 180**. This result motivated the separate replication above. Its 1,800 boards were excluded from every earlier split.

![Observed and predicted first-move changes after deeper search](evidence/reversals/report/reversals.png)

[Forecast results and limits](routing/README.md) · [Model](routing/model.json) · [Predictions](evidence/reversals/report/predictions.csv) · [Replication metrics](evidence/validation/metrics.json) · [Passing archive checks](https://github.com/pavparola/second-look/actions/runs/49968595045)

The batch tool uses the untouched [Stockfish development snapshot](https://github.com/official-stockfish/Stockfish/commit/84eda064146c63fa3b75464ad423d6bffce4d659) and positions from [official-stockfish/books](https://github.com/official-stockfish/books/tree/37751b08db745aa02babfa74056dd1168b9da803). To run it from the repository root on Linux with AVX2, Python 3.12, Git, Make and a recent C++ compiler, use

```bash
python3 -m venv .venv
.venv/bin/pip install chess==1.11.2
bash lab/build.sh control
python3 -c 'import json; print(*[r["fen"] for r in json.load(open("evidence/validation/batch-00.json"))["rows"]], sep="\n")' > example.fen
.venv/bin/python routing/router.py build/control/src/stockfish example.fen --skip-fifth > moves.csv
```

Supply one legal position per line with at least three available moves. [Detailed setup, training and reproduction](routing/README.md).

---

## Earlier experiment · Changing search order

The project began with a different question. Could searching a previously expensive alternative earlier improve playing strength?

The C++ patch changes move ordering at the root of [Stockfish development build 84eda064](https://github.com/official-stockfish/Stockfish/commit/84eda064146c63fa3b75464ad423d6bffce4d659). It leaves the neural network unchanged. **The first test did not demonstrate an improvement.**

[Worked example and engine comparison](DESIGN.md) · [C++ patch](second-look.patch) · [Frozen protocol](https://github.com/pavparola/second-look/tree/e59f4d8a87e440befe9e532bd2f9a3a591c90ab4) · [Cloud runs](https://github.com/pavparola/second-look/actions)

### What happened in 192 games?

Second Look scored **33/64 against Stockfish 19** but **29½/64 against its own unmodified parent**. The latter is the comparison that isolates the patch. The release uses a different network and predates other changes by the Stockfish team. Crediting the 33 points to this idea would be misleading.

| Matchup | Wins | Draws | Losses | Score | 95% paired bootstrap | Games |
|---|---:|---:|---:|---:|---:|---|
| Second Look vs. parent | 4 | 51 | 9 | 46.1% | 41.4–50.8% | [PGN](evidence/pilot/primary/games.pgn) |
| Placebo vs. parent | 10 | 46 | 8 | 51.6% | 46.1–57.0% | [PGN](evidence/pilot/placebo/games.pgn) |
| Second Look vs. Stockfish 19 | 12 | 42 | 10 | 51.6% | 44.5–58.6% | [PGN](evidence/pilot/release/games.pgn) |

Each row is scored from the first engine's perspective, with a half point per draw. One placebo game reached the move cap. All three intervals include 50%. These short games give no reliable Elo estimate. The next test should use new openings and equal clock time.

![Match scores with paired bootstrap intervals](figures/pilot.png)

The patch also trailed the placebo by 5.5 percentage points against the parent. The exploratory 95% interval for that difference was −12.5 to +1.6 points, resampling the same opening across both comparisons.

**Did the rule actually affect search?** At depth 12, Second Look picked a different final move on 4 of 32 positions and visited 2.8% more nodes in total. The median position had a node ratio of 1.00. The rule selected a challenger 23 times across 17 positions. Five of those selections finished that iteration in first place. With the rule switched off, all 32 best moves, scores and node counts matched the parent.

In [opening 12](lab/openings.txt#L12), the parent castled. Second Look chose a4 after considering it at depths 9 and 12. It took 19,953 nodes to reach depth 12 versus 13,817 for the parent. The example shows how the rule changes a decision. It does not establish which move was better.

[Position data](evidence/pilot/probe/probe.csv) · [Selections](evidence/pilot/probe/trace.csv) · [Full records and environment](evidence/pilot) · [Original run](https://github.com/pavparola/second-look/actions/runs/49963456483) · [Successful replay of 192 games](https://github.com/pavparola/second-look/actions/runs/49964730879) · [Replay code](analysis/audit.py)

### Try the original move-ordering patch

[Download the experimental Windows build](https://github.com/pavparola/second-look/releases/tag/pilot-1) for x64 CPUs with AVX2. Extract the ZIP and add `second-look.exe` as a UCI engine in a chess GUI. This unsigned research build is independent of the official Stockfish project. The [Windows smoke test](https://github.com/pavparola/second-look/actions/runs/49964046853) checked the UCI option, start-position perft through depth 4 (197,281 nodes) and a depth-12 search. The reported matches ran on Linux.

| UCI option | Default | Behavior |
|---|---|---|
| Second Look | On | Enable the experimental rule |
| Second Look Placebo | Off | When enabled with Second Look, promote the runner-up instead |
| Second Look Trace | Off | Emit depth, selected move and final leader for eligible completed iterations on the main thread |

### Pilot test design

From depth 8, search the previous best move first. Give one alternative the second slot if, in the last completed aspiration window, it accounted for at least 10% of all root effort and twice the effort of its nearest nonleading competitor. Require positive effort from both alternatives. Skip this heuristic for MultiPV, handicapped play, tablebase roots, mate-seeking iterations and fewer than three legal candidates.

The primary outcome is candidate score against the exact unmodified parent. Two separate comparisons test a placebo that promotes the runner-up under the same rule and the candidate against the [Stockfish 19 release](https://github.com/official-stockfish/Stockfish/releases/tag/sf_19). The latter includes all intervening upstream changes.

Each comparison uses the same 32 hand-selected openings with colors reversed, 20,000 requested nodes per move, one thread, 32 MiB hash, default NNUE and no tablebases. Draws can be claimed at the first opportunity. Unresolved games are drawn after 320 additional plies. Report all games, five pair-score counts and a descriptive percentile interval resampling openings (10,000 draws, seed 1901). No optional stopping or tuning on these results. This small pilot tests the idea and harness. It cannot settle a small Elo difference.

### Reproduce the pilot

To check the published results without running an engine, install Python 3.12 and run

```bash
python3 -m venv .venv
.venv/bin/pip install chess==1.11.2
.venv/bin/python analysis/audit.py evidence/pilot
```

To run fresh games on Linux with Git, GNU Make, a recent C++ compiler, Python 3.12 and AVX2, start in a clean clone and run

```bash
python3 -m venv .venv
.venv/bin/pip install chess==1.11.2
for target in candidate control stable; do bash lab/build.sh "$target"; done
.venv/bin/python lab/pilot.py all
```

For just the UCI engine, build `candidate` and use `build/candidate/src/stockfish`. Set `Second Look` to false for the off switch. Results go into fresh subdirectories of `results/`. See [the workflow](.github/workflows/pilot.yml).

## Credits

Stockfish is the work of [the Stockfish developers](https://github.com/official-stockfish/Stockfish/blob/84eda064146c63fa3b75464ad423d6bffce4d659/AUTHORS). This repository distributes a patch and experiment code under [GPLv3](LICENSE). The patch modifies engine.cpp, misc.cpp, search.cpp and search.h on December 16, 2026. The Windows prerelease ZIP includes the corresponding modified engine source, license, build recipe and identifier for the embedded upstream NNUE network. OpenAI Codex assisted with implementation, experiments and documentation. Claude Opus 5.5 reviewed the design.
