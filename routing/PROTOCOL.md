# Experiment 2 · Predicting search reversals

Freeze this protocol before collecting data. Use unmodified Stockfish 84eda064 on every arm. No reuse of pilot games. This is a batch analysis experiment that targets agreement with a deeper search. The reference is a proxy and shares the base model's biases.

## Data

Sample 1,600 distinct legal positions each from popularpos_lichess_v3, closedpos and endgames in [official-stockfish/books](https://github.com/official-stockfish/books/tree/37751b08db745aa02babfa74056dd1168b9da803) (CC0). Exclude positions with fewer than three legal moves, terminal positions, and pilot starts. Split by canonical board (including side swap and color reflection) before search, using 800 training, 200 calibration and 600 test positions per source. A split by position cannot exclude all related games.

Run independent 4,000, 24,000, 40,000 and 128,000 node searches with one thread, 16 MiB hash and ucinewgame between searches. Preserve each shallow search trajectory. The 128k best move is the reference. Do not use deeper analysis as an input feature.

## Locked comparisons

1. **Primary** · Predict whether the 4k move differs from the 128k move. Compare held-out Brier loss (mean squared probability error, lower is better) against a constant fitted on training data and against a baseline fitted on the shallow leader's final streak length. Also report ROC AUC. Fit a fixed gradient-boosted classifier on shallow search history and board features. Reserve calibration positions for logistic recalibration only.
2. **Compute allocation** · Give every test position 4k nodes, then restart only the highest-risk half at 40k. Compare exact agreement with the reference against a fresh flat 24k per position. The requested budget is equal, including restarted work. Compare with a simple final-streak routing policy. Also report actual searched nodes. Model and orchestration time are extra. Never use the reference move for routing.
3. **Selective analysis** · At 25% and 50% coverage, report how often low-risk 4k recommendations agree with the reference. Separately measure a fallback service that reruns the high-risk half at the full reference budget. That service is evaluated on faithful reproduction of a more expensive analysis. Agreement on fallback positions is automatic by construction.

Report 95% descriptive percentile intervals on paired differences by resampling test positions within source, 10,000 draws, seed 491. Treat batch routing assignments as fixed. Report all arms, retain failures and avoid tuning on test outcomes. No playing-strength inference.
