# Second Look

Can the work Stockfish spent ruling out a move help it decide what to search next?

An experimental C++ move-ordering patch for [Stockfish](https://github.com/official-stockfish/Stockfish/commit/84eda064146c63fa3b75464ad423d6bffce4d659), built on the December 13 development snapshot after Stockfish 19. This independent project makes no strength claim. The neural network is unchanged.

[Worked example and engine comparison](DESIGN.md) · [C++ patch](second-look.patch) · [Frozen protocol](https://github.com/pavparola/second-look/tree/e59f4d8a87e440befe9e532bd2f9a3a591c90ab4) · [Cloud runs](https://github.com/pavparola/second-look/actions)

## Protocol before the first run

From depth 8, search the previous best move first. Give one alternative the second slot if, in the last completed aspiration window, it accounted for at least 10% of all root effort and twice the effort of its nearest nonleading competitor. Require positive effort from both alternatives. Skip this heuristic for MultiPV, handicapped play, tablebase roots, mate-seeking iterations and fewer than three legal candidates.

The primary outcome is candidate score against the exact unmodified parent. Two separate comparisons test a placebo that promotes the runner-up under the same rule and the candidate against the [Stockfish 19 release](https://github.com/official-stockfish/Stockfish/releases/tag/sf_19). The latter includes all intervening upstream changes.

Each comparison uses the same 32 hand-selected openings with colors reversed, 20,000 requested nodes per move, one thread, 32 MiB hash, default NNUE and no tablebases. Draws can be claimed at the first opportunity. Unresolved games are drawn after 320 additional plies. Report all games, five pair-score counts and a descriptive percentile interval resampling openings (10,000 draws, seed 1901). No optional stopping or tuning on these results. This small pilot tests the idea and harness. It cannot settle a small Elo difference.

## Reproduce

On Linux with Git, GNU Make, a recent C++ compiler, Python 3.12 and AVX2:

```bash
python3 -m venv .venv
.venv/bin/pip install chess==1.11.2
for target in candidate control stable; do bash lab/build.sh "$target"; done
.venv/bin/python lab/pilot.py all
```

For just the UCI engine, build `candidate` and use `build/candidate/src/stockfish`. Set `Second Look` to false for the off switch. Results go into fresh subdirectories of `results/`. See [the workflow](.github/workflows/pilot.yml).

## Credits

Stockfish is the work of [the Stockfish developers](https://github.com/official-stockfish/Stockfish/blob/84eda064146c63fa3b75464ad423d6bffce4d659/AUTHORS). This repository distributes a patch and experiment code under [GPLv3](LICENSE). The patch modifies engine.cpp, misc.cpp, search.cpp and search.h on December 16, 2026. No engine binaries or network weights are distributed here. Code and experiment design were assisted by OpenAI Codex with design review from Claude Opus 5.5.
