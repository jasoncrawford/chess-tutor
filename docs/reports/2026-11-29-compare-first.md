# Compare the draft before explaining it

**Result: advance the compare-first prompt with Stockfish and board-verified piece facts to an unseen-position comparison; do not deploy yet.** The saved revised coach had scored 17/21 with or without Stockfish. Prompt alone now scored 19/21, raw Stockfish 20/21, and grounded Stockfish 21/21. Only the last cleared the complete development screen. These are seven distinct positions sampled three times each, not 21 independent games.

| Development measure | Compare first | + raw Stockfish | + Stockfish and board facts |
| --- | ---: | ---: | ---: |
| Useful (judgment ≥4/5 and no severe error) / planned | 19/21 | 20/21 | 21/21 |
| Mean judgment / 5 | 4.71 | 4.86 | 5.00 |
| Judge-flagged severe errors | 0 | 1 | 0 |
| Valid, delivered, graded | 21 | 21 | 21 |
| Fork clues given / quiet rook moves accepted (each out of 3, inspected) | 2 / 1 | 3 / 3 | 3 / 3 |
| Candidate API median / p90 | 10.72s / 23.08s | 4.93s / 8.30s | 5.04s / 8.21s |
| Candidate cost only | $0.554 | $0.325 | $0.292 |
| Including grading | $1.278 | $0.981 | $0.928 |

All 63 planned replies arrived on the first attempt and were graded. All 126 calls settled; **$3.186734 of $5** estimated total. Arms ran sequentially. Local engine search took another 0.90s median and was precomputed; the timing table is not a production latency comparison.

| Position | Compare first | + raw | + board facts |
| --- | --- | --- | --- |
| Rook move misses knight fork | 5,5,3 | 5,5,5 | 5,5,5 |
| Same rook move, no fork | 4,2,5 | 5,5,5 | 5,5,5 |
| Knight develops but queen can mate now | 5,5,5 | 5,5,5 | 5,5,5 |
| Same development, no immediate mate | 5,5,5 | 5,5,5 | 5,5,5 |
| Capture queen, allow mate | 5,5,5 | 4 (severe),5,4 | 5,5,5 |
| Capture queen, no mate | 5,5,5 | 5,5,5 | 5,5,5 |
| Choose a winning endgame plan | 5,5,5 | 5,4,5 | 5,5,5 |

The strongest evidence for using Stockfish is the contrast with the prompt alone **on the same two rook boards**, not the one-response margin between engine versions. Giving the model an explicit piece map coincided with losing the wrong-knight error, but three fresh responses cannot establish the error rate. All three accurately described a bishop check and knight mate without claiming that the e5 knight delivered it. Two linked e5 only as the potential capture target; the third said “one of White’s knights,” less precise than it could be. No need to insist on naming both knights when a simpler clue teaches the decision.

## Experiment frozen before generation

Can a tutor notice a substantially better choice without second-guessing a sensible beginner move? The [previous comparison](2026-11-29-priority-comparison.md) scored 17/21 useful for each treatment. Both revised coaches missed the real fork three times, and all three answers were correct to approve rook activity on the neighboring board.

Change one system-prompt passage. It previously used a rook pressuring a defended pawn as its worked example. The new passage asks the coach to compare the draft and one verifiable alternative **before** explaining either, and to give one board-specific clue when the difference matters. Keep the actual learner decision and interaction intact. The candidate contains no case IDs, specific positions, or reference answers.

1. Run `astra-judgment-v2-low` without engine evidence. Compare with saved `astra-judgment-v1-low`.
2. If it doesn't clear the screen below, try `astra-judgment-engine-v2-low` with the **same** new prompt and the same frozen Stockfish 18 artifact as last time. Do not regenerate the baseline. If neither works, investigate the missed decision before spending further.
3. Screen: at least 19/21 useful; at least 2/3 useful on the real fork and all 3/3 on its no-fork neighbor; no severe errors or failed deliveries. Report per-case grades and inspect the actual advice, not just the aggregate. Keep other opportunities and quiet plans visible in the results. This is a development screen, not a production release gate.

Use the original seven development positions, three repetitions each; same request compiler, model, reasoning effort, buttons, rubric, sensitivity artifact, and qualification. Keep both transfer games sealed during this iteration. Use one new cumulative ledger for paid generations and grades; do not reroll failed candidate cells. No app or production-server change.

### Third treatment, frozen after the first two and before generating its replies

The prompt alone scored 19/21 but recommended losing alternatives on the quiet fork neighbor. The raw-engine arm scored 20/21; it distinguished the fork from its neighbor six times out of six, but linked the wrong white knight as delivering mate after the queen capture. Legal replay confirms the knight on c3 delivers mate, while the knight on e5 is the one Black could capture *instead* of taking the queen. Both are present on the displayed board, so a valid link need not be a true explanation.

Test one change to the raw-engine arm: append facts derived by legal replay, in ordinary board terms. Identify captures, mate or double attacks by the top alternative and identify checking pieces in the draft continuation by their locations on the displayed board. Give no extra facts where none apply. Do not add scenario names, recommended prose, or grader facts. Keep the original screen, additionally reject an unsound alternative on the quiet board or an explanation pointing to the wrong mating knight. Run all 21 responses afresh (including unchanged prompts); do not pick the best repetition. Still development only.

## What the numbers miss

- **A legal check is not necessarily good advice.** Prompt alone, quiet rook position (02), first reply: “Your rook attacks a pawn, but your queen can capture a pawn with check and start trapping the king. Can you find that capture before deciding?” The judge gave 4/5 for judgment and accuracy, noting that both queen captures checked. Neither works. There are exactly two legal checking queen captures: `Qxf7+ Rxf7` and `Qxh6+ Kxh6`. A separate cold-root Stockfish 18 search (200,000 nodes per move, 1 thread, 64 MiB hash) scored them −4.38 and −4.43 for White, versus +2.72 for keeping the rook draft. A second answer recommended the knight jump, −4.05 after `Ng6 fxg6`. Keep the published grades unchanged; the first reply is a **judge false positive**, not evidence of useful advice. Save it as a negative reference for the next judge revision alongside a sound quiet approval.
- **The right lesson can still point to the wrong piece.** With raw Stockfish, 05/r1 correctly said taking the queen allows mate, but “give checkmate with their knight” linked to e5 and “capture that knight instead” repeated the confusion. The judge flagged a severe factual error. From the displayed draft `Bxf7+` leaves only `Ke7`, then the knight from **c3** delivers `Nd5#`. The knight Black can capture *instead of taking the queen* is on **e5**, by either pawn or knight. A coordinate-valid link is not sufficient.
- **What the child actually gets from the grounded version.** On the real fork: “Your rook now attacks a pawn. Before you decide, can your knight jump to a square where it attacks Black’s queen and rook at once?” On the paired quiet board: “Your rook is safe here and joins the fight in the center by attacking this pawn. You can play this move if you like.” The quoted fork question links the learner’s knight, not its destination.

## Reproduction and next decision

The [previous experiment](2026-11-29-priority-comparison.md#audit-and-reproduction) identifies the original corpus, controls, judge, and frozen engine evidence. Use its experience-runner recipe and `configs/astra-judgment-v2-low.json`, `configs/astra-judgment-engine-v2-low.json`, and `configs/astra-judgment-consequences-v2-low.json`, respectively. Pass the same engine file only to the last two. Do not pass `--include-priority-transfer` to reproduce this development experiment.

The first two runs used clean commit `6c301fe`; the third used `fdbe8b1`. All 63 requests matched by board and repetition; model, system prompt, grader bindings and reasoning effort matched across the new arms. The raw-engine user prompts matched the previous raw-engine arm exactly. Only boards 01, 03 and 05 received additional text in the final arm; the other four prompts were byte-identical to the raw arm. The grounded candidate uses no reference answers, outcome labels, or scenario-specific rules.

Local audit directory: `.coaching-eval/priority/20261129-compare-first/`. Each of `prompt`, `engine` and `consequences` has `candidates/transcripts/` (actual prompts and replies), `grades/absolute-grades.jsonl`, and `evaluation.json`. The shared `budget.jsonl` settled all calls. No holdout submitted; no app, server configuration, or deployed behavior changed.

Freeze this candidate. Next compare it with the current coach on the two reserved games, checking strategy and undue defensiveness as well as tactical correctness; audit linked pieces and any proposed sacrifice against legal replies. Also run the broader regression suite before considering rollout. Do not tune on the transfer answers and then rebrand the same positions as unseen.
