# Which move deserves the next search?

Imagine the engine has already decided that a knight move looks best. On the next pass, it will search that move first. Should it then check a forcing capture, a quiet move it often likes, or the alternative it just spent a surprisingly long time ruling out?

That last possibility is the bet behind [Second Look](second-look.patch). The experiment changes search order at the current board position, called the root. It has no opening rules, special positions, or learned parameters.

## What each engine contributes

**Stockfish.** A search algorithm explores the consequences of legal moves. Its neural network, NNUE, helps estimate the value of a position when the search needs a score. Moving a knight changes only a small part of the board, so NNUE can often reuse much of the preceding calculation. That makes evaluating many positions on a CPU practical. Stockfish 19 introduced SFNNv16 and retired the secondary network. This experiment leaves the development engine's network and evaluation intact. [NNUE introduction](https://github.com/official-stockfish/nnue-pytorch/blob/master/docs/nnue.md) · [Release notes](https://github.com/official-stockfish/Stockfish/releases/tag/sf_19)

**Leela Chess Zero.** In a typical Lc0 search a neural policy suggests promising moves. A tree search combines those priors with what it learns by visiting positions. That inspired a much narrower question here. Does the distribution of previous search work contain information worth using in move ordering? Stockfish node counts are affected by pruning, move order, and cached results. They are neither move probabilities nor equivalent to Leela visit counts. The project uses no Leela inference or code. Stockfish already credits Leela training data in its [acknowledgments](https://github.com/official-stockfish/Stockfish/tree/84eda064146c63fa3b75464ad423d6bffce4d659#acknowledgements). [Lc0 search primer](https://lczero.org/dev/lc0/search/alphazero/) · [Lc0 repository](https://github.com/LeelaChessZero/lc0)

**Torch.** Chess.com documents its use of tools including PyTorch NNUE and OpenBench, and acknowledges Leela data in some networks. I found no official public source release that would let me verify or reuse its search techniques. No Torch internals are assumed here. [Torch announcement](https://www.chess.com/news/view/torch-chess-engine) · [Analysis release](https://www.chess.com/news/view/torch-engine-available-on-chesscom)

## A worked example

Stockfish searches to successively greater depths. On a given pass it may first look for a score in a narrow range, called an aspiration window. When the score falls outside that range, it tries again. We record each move's cumulative node count just before each attempt. Subtracting the last snapshot isolates work in the final completed window. Stockfish's own cumulative measurement remains available for time management.

Suppose that window spent 10,000 nodes across the legal moves.

| Move | Nodes | Next pass |
|---|---:|---|
| Previous winner | 6,400 | First in all modes |
| Alternative A | 2,000 | Promoted by Second Look |
| Alternative B | 800 | Promoted by placebo |
| Eight other moves | 100 each | Ordinary ordering |

Here A used 20% of the work and 2.5 times B's share. Both thresholds pass. If A had used 1,500 nodes and B had used 900, neither mode would promote anything. The cutoffs are hypotheses frozen before testing.

An early strong alternative can raise the score other moves must beat and save work. A complex but inferior alternative could waste that same budget. Moving a candidate earlier can also change how deeply Stockfish searches it. The [parent search](https://github.com/official-stockfish/Stockfish/blob/84eda064146c63fa3b75464ad423d6bffce4d659/src/search.cpp) already uses root effort for other purposes.

## What the controls can tell us

1. **Off switch.** At depth 12 the patched engine with Second Look disabled must match the parent on best move, score, and node count in every opening. A separate three-line MultiPV check tests the bypass. These are bounded regression checks.
2. **Placebo.** The next most expensive nonleader gets the same opportunity under the same thresholds. Once games diverge, actual selection frequency can differ. This is an active comparison, and the runner-up could be informative too.
3. **Release comparison.** Only the development control isolates the patch. Comparing to stock 19 also measures changes made upstream since release.
4. **Trace.** Each row records a gated choice and the leader at the end of that depth. A move might already have been second. A trace entry alone cannot establish that a promotion changed the search or caused a win.

## Interpreting a small sample

The scoring unit is one opening played twice with reversed colors. Candidate scores of 0, ½, 1, 1½ or 2 points per pair form the five counts in each summary. Resampling whole pairs preserves the link between the two games. The same openings across comparisons also allow a paired exploratory contrast between the candidate and placebo. For that contrast, subtract their scores against the parent within each opening before resampling.

These are hand-picked positions. Related lines and few decisive pairs limit how well a bootstrap interval generalizes. Fixed-node matches control requested search work, and the engine may slightly overshoot a limit. Equal node budgets say little about wall-clock overhead. A convincing follow-up would freeze the implementation, use unseen varied openings, test at equal clock time on matched machines, and confirm any result at a longer time control. A large independent test would be necessary before claiming an Elo gain.
