# Compare the draft before explaining it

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
