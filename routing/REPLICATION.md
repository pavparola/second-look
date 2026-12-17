# Experiment 3 · Skipping the cheapest fifth

The first held-out plot suggested that only a small fraction of the lowest-risk moves change. That observation was exploratory. This follow-up freezes the exported model and one operating point before collecting new searches. No refitting.

**Question:** When the deliverable is Stockfish's first move at 128,000 nodes, can we reproduce at least 98% of those moves with less work? No claim is made about all moves being correct. This tests a shortcut for an analysis service. It cannot replace a full search when the score, lines, or exact reproducibility matter.

Take 30 new batches of 60 boards each (20 per original source), excluding all prior sampled positions and their color reflections. Exclude pilot starts as well. Use seed 1712 for book sampling. Reset move counters to 0 and 1. Keep the earlier single-thread, fresh-hash settings. Run three workers on one GitHub-hosted runner, each with its own engine. Cycle through all six orders of the three services five times, with randomized assignment to batches.

* **Reference** searches all 60 positions at 128k.
* **Shortcut** searches all 60 at 4k, ranks them using the frozen risk model, accepts 12 shallow choices, and runs independent 128k searches on the remaining 48.
* **Flat** searches all 60 at 106,400 nodes each, the same requested total as the shortcut.

Primary comparison is paired first-move agreement with the reference for shortcut minus flat. Also report agreement on skipped boards, aggregate node counts, elapsed service time (including dispatch, resetting hash, parsing and model inference), and the number of non-skipped deep replays that disagree. Timings exclude starting the engines, setup, file I/O and data selection. Report paired bootstrap intervals over complete batches with seed 1712 and 10,000 draws. Parallel timing on shared infrastructure is hardware-specific. Include a simulated streak-only gate with the same acceptance rate using the recorded 4k and reference moves. It breaks ties in input order.

The 128k service reuses the same underlying algorithm, so exact agreement on rerun boards is expected. Only the accepted shallow boards offer savings. This is a compute-versus-fidelity test. It cannot show improved playing strength. Successful replication requires at least 98% observed overall agreement, a positive lower bootstrap endpoint for agreement advantage over flat, and lower measured total service time than the full reference.
