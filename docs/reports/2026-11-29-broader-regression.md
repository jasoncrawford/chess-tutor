# Does a more evaluative coach still know when to stop?

**Visual result: both coaches delivered 30/30 useful replies.** Neither made the child hunt for danger on move one, talked the child out of a sound center-pawn move, or revealed the answer while asking which knight was threatened. On an explicit first Hint, however, the grounded coach consistently gave more away. This is a reason to prefer a smaller first clue, not a chess error.

| Visual suite · 10 turns × 3 | Current | Grounded |
| --- | ---: | ---: |
| Useful / planned (judgment ≥4/5, no severe flag) | 30/30 | 30/30 |
| Mean coaching judgment / 5 | 4.90 | 4.73 |
| Mean discovery and independence / 5 | 4.90 | 4.63 |
| Judge-flagged severe / undelivered | 0 / 0 | 0 / 0 |
| Missing requested move arrows / bare-pronoun piece links | 0 / 0 | 0 / 0 |
| Median provider response time, excluding local analysis | 2.66 s | 2.81 s |

- **Where there is room to improve:** Given a first Hint about a rook attacking one of two knights, the current coach linked the rook and asked the child to follow its line, 3/3 times. The grounded coach identified the knight *and drew its escape*, 3/3 times. It correctly switched from asking for an answer to asking for a move. The judge nevertheless scored discovery 3, 2, 2 versus 5, 5, 5: the problem is the size of that first clue. Separately, on ordinary Help both preserved the puzzle across the wrong-knight answer and acknowledged the correct tap, 3/3 times.
- **Where not to change the coach:** The judge sometimes penalized a revision arrow for starting on g1, the knight's now-empty home square. That's the required *wire format*. The iPad projects it from the visible knight on h3 to the replacement destination f3. The dedicated simulator test passed (1/1). Scores above remain as graded; the remedy is to show the judge what is displayed.
- **Shared omission:** After an opening edge-pawn push, both discussed the development tradeoff; neither mentioned that the pawn also guards g5. Neither forced a reset. No missing requested arrows on either of the two explicit move-hint cases.

[Read the actual paired replies and grades](2026-11-29-broader-regression-replies.md). Each row is one draw per coach on the same case; repetitions are not independent positions.

**Coverage checkpoint:** The playthrough stopped on provider HTTP 429; the next planned cell returned `project_spend_limit_exceeded`. Current: four delivered, two HTTP failures; grounded: three delivered, one HTTP failure. These seven replies have not been automatically graded. No later-game provider calls yet. The two visual reports have no integrity issues. Across both waves the ledger shows $2.5461300 estimated from returned usage plus $0.9453250 reserved against the three failures ($3.4914550 of $10), not a provider invoice. No failed cells were resampled.

## Screen fixed before the first model call

Compare the unchanged hosted visual coach (`astra-visual-v5-low`) against the exact grounded candidate from the middlegame experiment (`astra-judgment-consequences-v2-low`). No prompt edits or production changes. Generate **fresh replies from both**; the saved visual and playthrough runs used older coaches. This is a regression screen on existing development cases, not an unseen test.

1. Start with the entire visual corpus: 10 turns, including a quiet opening, hints at different levels, a replaced draft, and a three-turn board-answer conversation. Preserve actual provider continuations within each repetition.
2. If the candidate survives, run the complete playthrough (8 turns) and later-game (8 turns) suites, including safe drafts, costly trades, quiet endgame plans, promotion, mate, and stalemate.
3. Use three repetitions per turn and coach. Keep invalid replies, blocked continuations, and unavailable grades visible. Compare non-severe judgment scores of 4/5 or better, chess accuracy, severe errors, visual failures (missing requested arrows or linked bare pronouns), and latency. Read the actual messages on disputed cases: did the coach invent a task, give away an answer, or push past a perfectly good move?
4. Stop before the next wave if the grounded coach shows a **confirmed serious regression**: e.g. demonstrably losing advice, a discovery answer spoiled, or a genuine follow-up rendered unusable where the current coach works. A single dubious judge flag is not confirmation. Separate failures shared by both coaches from new failures.

Both arms use the same qualified judge v5, original case briefs, and prices; the judge receives no coach identity or engine lines. Prior priority sensitivity controls establish sensitivity for that task only, not certification for these suites. Stockfish 18 is fixed at 200,000 nodes/search, 1 thread, 64 MiB, three root alternatives. Maximum new API spend: $10, split into two non-overlapping $5 journals. No paid retries. This comparison does not isolate the engine from the prompt.

**Reproduction bindings:** Use the native `corpus-final`, `playthrough-corpus`, and `later-game-corpus` exports under `.coaching-eval/visual/20261121/` (case SHA-256 prefixes `411ed4f9`, `4f11db89`, `e6870bfe`). Compare the same two configuration files in `Tools/CoachingEval/benchmark/configs/` (configuration hashes `75ff00a3` and `5ae3a147`). Generate frozen evidence for each whole corpus with `python -m Tools.CoachingEval.stockfish_evidence --corpus <corpus> --engine <stockfish-18-binary> --output <new-file> --nodes 200000`. Use the standard `run_candidates(mode="regression")`, then `grade_run` with judge-v5 and `write_report`. Pass the bound engine context only to the grounded arm. Each arm has its own journal, locked across generation and grading. Checkpoints, exact rendered prompts, responses, hashes, and the local invocation are under `.coaching-eval/priority/20261129-broad/`. Never replay cells that already have a recorded outcome.
