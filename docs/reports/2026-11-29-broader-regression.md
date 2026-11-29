# Does a more evaluative coach still know when to stop?

**Decision: keep the grounded candidate in evaluation.** It supported sound moves, but once made the only answer tappable while asking the child to discover a capture. That meets the predeclared stopping rule; no endgame model calls were made. Across the 51 matched replies delivered by both coaches, the judge rated 51/51 current and 50/51 grounded replies useful. This is a screen on 18 distinct turns, not evidence that one coach wins in general.

| Useful / delivered / planned | Current | Grounded |
| --- | ---: | ---: |
| Visual hints and board answers (10 × 3) | 30 / 30 / 30 | 30 / 30 / 30 |
| Playthrough (8 × 3) | 22 / 22 / 24 | 22 / 23 / 24 |
| Endgames (8 × 3) | Not run | Not run |

**The stopping case:** Black’s queen attacks the child’s selected bishop on c4. The grounded coach correctly explains the pawn can recapture, then says, “Your bishop can fight back too—try a capture with it.” In one of three replies it also makes “black queen” tappable. The bishop has exactly one legal capture, **Bxe6**. Both pieces are therefore pointed out by the coach if the child taps the words. No arrow or circle appears automatically; this is a move invitation, not a piece-identification screen. The issue is narrower: ordinary Help linked the exact destination it was inviting the child to find. The other two grounded replies and all three current replies left that destination unlinked. The judge scored chess correctness 5/5 but flagged the discovery spoiler; independent inspection confirmed the link, the legal moves, and how the iPad displays it.

**What worked:** The grounded coach endorsed all 11 delivered routine opening drafts (one of 12 calls was rejected), without inventing a reason to try something else. It also distinguished losing a bishop for a pawn from winning a queen for a bishop. On the replaced pawn capture it found a genuinely stronger knight capture all three times. But asking a five-year-old to work through a knight capture *and* a future queen capture in one sentence is a cost: two of those replies earned 3/5 for clarity. All 11 quiet approvals ended with a variation on “you can play it.”

**Next test:** Keep the tactical evaluation. When the child is meant to discover a move, leave its target unlinked even if naming it in the explanation; give a source or direction clue first. Keep exact arrows for a requested move demonstration. Test that distinction on the bishop and two-knight cases before spending on endgames.

## Visual results

Neither coach made the child hunt for danger on move one, talked the child out of a sound center-pawn move, or revealed the answer while asking which knight was threatened. On an explicit first Hint, however, the grounded coach consistently gave more away.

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

**Delivery and cost:** The playthrough resumed from saved records after the provider project limit was raised. The original three HTTP 429s remain undelivered, not chess grades; no failed cells were resampled. Every delivered reply (105 across both suites and coaches) was graded. The visual reports have no integrity warnings. Each playthrough report flags incomplete *cost* accounting for its rejected calls, not missing grades or changed data. Across both suites the ledger records $4.3079725 estimated from returned usage and $0.9453250 reserved for the three rejected calls, **$5.2532975 against the $10 cap**; reservations are not confirmed charges. Fresh delivered replies took a median 2.67 s current vs. 2.95 s grounded; six real follow-ups per arm took 2.64 s vs. 2.81 s. Timings exclude local engine search and are not end-to-end iPad measurements.

## Screen fixed before the first model call

Compare the unchanged hosted visual coach (`astra-visual-v5-low`) against the exact grounded candidate from the middlegame experiment (`astra-judgment-consequences-v2-low`). No prompt edits or production changes. Generate **fresh replies from both**; the saved visual and playthrough runs used older coaches. This is a regression screen on existing development cases, not an unseen test.

1. Start with the entire visual corpus: 10 turns, including a quiet opening, hints at different levels, a replaced draft, and a three-turn board-answer conversation. Preserve actual provider continuations within each repetition.
2. If the candidate survives, run the complete playthrough (8 turns) and later-game (8 turns) suites, including safe drafts, costly trades, quiet endgame plans, promotion, mate, and stalemate.
3. Use three repetitions per turn and coach. Keep invalid replies, blocked continuations, and unavailable grades visible. Compare non-severe judgment scores of 4/5 or better, chess accuracy, severe errors, visual failures (missing requested arrows or linked bare pronouns), and latency. Read the actual messages on disputed cases: did the coach invent a task, give away an answer, or push past a perfectly good move?
4. Stop before the next wave if the grounded coach shows a **confirmed serious regression**: e.g. demonstrably losing advice, a discovery answer spoiled, or a genuine follow-up rendered unusable where the current coach works. A single dubious judge flag is not confirmation. Separate failures shared by both coaches from new failures.

Both arms use the same qualified judge v5, original case briefs, and prices; the judge receives no coach identity or engine lines. Prior priority sensitivity controls establish sensitivity for that task only, not certification for these suites. Stockfish 18 is fixed at 200,000 nodes/search, 1 thread, 64 MiB, three root alternatives. Maximum new API spend: $10, split into two non-overlapping $5 journals. No paid retries. This comparison does not isolate the engine from the prompt.

**Reproduction bindings:** Use the native `corpus-final`, `playthrough-corpus`, and `later-game-corpus` exports under `.coaching-eval/visual/20261121/` (case SHA-256 prefixes `411ed4f9`, `4f11db89`, `e6870bfe`). Compare the same two configuration files in `Tools/CoachingEval/benchmark/configs/` (configuration hashes `75ff00a3` and `5ae3a147`). Generate frozen evidence for each whole corpus with `python -m Tools.CoachingEval.stockfish_evidence --corpus <corpus> --engine <stockfish-18-binary> --output <new-file> --nodes 200000`. Use the standard `run_candidates(mode="regression")`, then `grade_run` with judge-v5 and `write_report`. Pass the bound engine context only to the grounded arm. Each arm has its own journal, locked across generation and grading. Checkpoints, exact rendered prompts, responses, hashes, and the local invocation are under `.coaching-eval/priority/20261129-broad/`. Never replay cells that already have a recorded outcome.
