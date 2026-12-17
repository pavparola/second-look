# Predicting when Stockfish will change its move

**Follow-up.** The frozen model was tested on [another 1,800 positions](../evidence/validation/metrics.json). The [main report](../README.md) covers the timing result. This page documents how the model was developed and tested before that follow-up.

Stockfish searches the position repeatedly, going deeper each time. Suppose a short search keeps recommending the same move. Is it safe to spend the remaining compute somewhere else?

Second Look forecasts one specific event. Will the first move at 4,000 nodes differ from the first move at 128,000 nodes? It works from the shallow search's output, so it does not require retraining Stockfish or running another neural network. It is designed for offline review of a batch of chess positions. It is independent of the move-ordering patch in the original experiment.

![Predicted and measured reversal rates across ten risk groups](../evidence/reversals/report/reversals.png)

## What the model learned

On **1,800 held-out boards**, 677 first moves changed. Sorting the boards by risk put **1 change in the lowest 180** and **135 in the highest 180**. That split was exploratory. The preset lowest quarter had 410 matches out of 450 (91.1%). The shallow move matched on 62.4% of all boards.

The model uses score swings, repeated choices of the same move, shared moves in successive lines, depth, node counts, the final search bound, and board features such as material, checks and captures. A 100-tree gradient-boosted classifier with depth-two trees fits on 2,400 boards. A separate 600 positions fit a logistic recalibration of its scores. The inference code reads plain JSON and requires only Python and the chess package.

| Forecaster | Brier loss ↓ | ROC AUC ↑ |
|---|---:|---:|
| Training reversal frequency | 0.2347 | 0.500 |
| Consecutive iterations favoring the final move | 0.2016 | 0.716 |
| Second Look | **0.1887** | **0.762** |

Brier loss is the average squared difference between the predicted probability and the observed zero-or-one outcome. Relative loss fell by 6.4% against the streak rule. The absolute reduction was 0.0129, with a 95% paired bootstrap interval of 0.0082–0.0175. AUC measures how often a changed move ranks above an unchanged one, counting a tie as half. Performance varied by source. AUC was 0.690 on popular positions, 0.718 on closed positions and 0.836 on endgames.

## What better forecasts bought

For a fixed budget, run every board to 4k. Reanalyze only the highest-risk half from scratch at 40k. This costs 24k requested nodes per position on average, including restarts.

| Method | First moves matching the 128k run | Actual nodes |
|---|---:|---:|
| Uniform 24k | 1,361 / 1,800 (75.61%) | 43,226,771 |
| Shortest final streak first | 1,380 / 1,800 (76.67%) | 43,227,130 |
| Forecast first | 1,382 / 1,800 (76.78%) | 43,227,090 |

The improvement over uniform search was 1.17 percentage points (95% interval −0.67 to +2.94). The learned rule gained just two matches over streak routing. Neither difference establishes an advantage. In endgames the learned allocation actually lost two points of agreement relative to uniform search. Predicting a reversal and predicting the benefit of another 40k nodes are different problems.

In the separate half-batch fallback test, the engine reran the highest-risk 900 boards at 128k. This reproduced 1,616 of 1,800 reference moves with 122,475,310 nodes versus 230,542,791 for the full reference. Those 900 matches were guaranteed in the offline calculation. The fresh timing experiment tests the shortcut with actual reruns.

## Run the analysis

Use the unmodified development snapshot 84eda064 for these results. The Windows pilot prerelease is a different search experiment. The example uses Linux x64 with AVX2, Git, Make, Python 3.12 and a recent C++ compiler. Run from the repository root.

```bash
python3 -m venv .venv
.venv/bin/pip install chess==1.11.2
bash lab/build.sh control
.venv/bin/python routing/router.py build/control/src/stockfish routing/demo.fen
.venv/bin/python routing/router.py build/control/src/stockfish positions.fen --skip-fifth > choices.csv
```

Replace `positions.fen` with one legal, nonterminal FEN per line, each with at least three legal moves. The example file is a smoke test. Use full batches of 60 for the follow-up policy. The output includes the estimated probability of change, the first and final UCI moves, total nodes and the second-pass budget. The shortcut accepts the lowest-risk fifth rounded down, so a final batch with fewer than five boards gets full reanalysis. The default policy uses 40k on half the input. Use `--fallback` for 128k on half.

## Reproduce the forecasts without playing chess

```bash
python3 -m venv .venv
.venv/bin/pip install -r routing/requirements.txt
.venv/bin/python routing/fit.py evidence/reversals/traces results/reversals
.venv/bin/python routing/verify.py evidence/reversals/traces results/reversals results/reversals/reversals.png
```

The first command after installation refits from archived searches. Verification downloads the three pinned [Stockfish books](https://github.com/official-stockfish/books/tree/37751b08db745aa02babfa74056dd1168b9da803) (CC0), rebuilds the split, recalculates every held-out probability and checks the score and resource totals. To collect from scratch, run `.venv/bin/python routing/collect.py build/control/src/stockfish` with a fresh `traces/` folder. Each engine uses one thread, 16 MiB hash and a full reset between searches. Small node overshoots are counted. Position histories are unavailable, so the sampler resets halfmove and fullmove counters.

The samples are equally weighted across three sources. Color-reflected duplicates were excluded, though related positions could remain. The label is exact first-move agreement with one search budget and one engine. Several moves may be equally good. The result does not establish better moves, higher Elo or transfer to long analysis, different engines, more threads or tournament clocks.

[Frozen protocol](PROTOCOL.md) · [Collection](https://github.com/pavparola/second-look/actions/runs/49965585222) · [Training, audit and demo](https://github.com/pavparola/second-look/actions/runs/49966913224) · [All predictions](../evidence/reversals/report/predictions.csv) · [All metrics](../evidence/reversals/report/metrics.json) · [Fresh test plan](REPLICATION.md)

## Check the independent replication

With the same training environment installed, use the following commands. The first recomputes all headline statistics offline. The second also checks the sample against upstream books, ordering, legal moves, the risk cutoff and the public router on replayed searches.

```bash
.venv/bin/python routing/replicate.py report evidence/validation
.venv/bin/python routing/check_batches.py
```

For fresh timings, build the control, create a new `validation/` directory and run `.venv/bin/python routing/replicate.py build/control/src/stockfish`. This reuses the same positions. Machine load and CPU speed will change time measurements. See [the workflow](../.github/workflows/replicate.yml).
