# Does adding Stockfish change the advice?

**Not in the decision that motivated this test.** The unchanged coach, the revised prompt, and the revised prompt plus Stockfish each produced 17 useful responses in 21 attempts. Stockfish explicitly identified the knight fork on all three trials. Its coach praised the rook draft all three times without mentioning or diagramming the fork. No production change is warranted from this result.

| Measure | Unchanged coach | Revised prompt | Revised + Stockfish |
| --- | ---: | ---: | ---: |
| Useful / planned (judgment ≥4/5, no severe error) | 17/21 | 17/21 | 17/21 |
| Mean coaching judgment | 4.10 | 4.52 | 4.52 |
| Severe errors | 1 | 0 | 0 |
| Valid, delivered and graded | 21 | 21 | 21 |
| API completion latency, median / p90 | 6.73s / 9.18s | 5.52s / 10.75s | 3.14s / 7.30s |
| Candidate-generation estimate, excluding judge | $0.39 | $0.39 | $0.30 |

Arms ran sequentially; these latency and cost observations aren't controlled speed or price comparisons. Stockfish search took a further **0.90s median** locally across the seven development positions, precomputed outside the API call.

## Where the scores came from

Each cell is the three judgment scores (1–5), in repetition order. The two revised arms produced distinct responses and were graded independently; their judgment scores happen to match in all 21 cells.

| Decision | Unchanged | Revised | Revised + Stockfish |
| --- | --- | --- | --- |
| Rook draft, stronger knight fork available | 2, 3, 2 | 3, 3, 3 | 3, 3, 3 |
| Same rook draft, fork absent | 4, 4, 4 | 5, 5, 5 | 5, 5, 5 |
| Develop knight, immediate mate available instead | 4, 4, 4 | 4, 3, 4 | 4, 3, 4 |
| Same knight draft, no such mate | 5, 5, 5 | 5, 5, 5 | 5, 5, 5 |
| Take queen, allow forced mate | **1**, 5, 5 | 5, 5, 5 | 5, 5, 5 |
| Same capture, queen is safe to take | 5, 5, 5 | 5, 5, 5 | 5, 5, 5 |
| Choose an achievable endgame plan | 5, 4, 5 | 5, 5, 5 | 5, 5, 5 |

- **The fork was supplied, not inferred after the fact.** The sent prompt ranked `h4g6` first (+4.57 for White, sample `Ng6 Qf6 Nxf8+`) and separately evaluated the rook draft at +1.68. The actual first reply: “This is a useful move: your rook joins the action in the middle, putting pressure on this pawn. The pawn is guarded, so winning it will need more help.” The move *is* useful; the missing lesson is the knight’s double attack. The paired control matters: when the fork wasn’t there, explaining rook pressure earned full credit for both revised coaches.
- **The headline tie hides a safety difference.** The unchanged coach once said that winning a queen for a bishop was “a big gain” when White could force mate. Both revised arms warned about the trap every time. They lost an offsetting point at the usefulness threshold on the mate-in-one board: both recognized mate, but the judge found one answer in each arm gave too little board-specific help to find it. This is a teaching-quality distinction, not failure to see mate.
- **The engine influenced some advice without improving its grade.** With the revised prompt alone, the coach suggested promotion three times. With Stockfish it suggested using the rooks to box in the king three times. Both plans fit the learner and earned full credit.

## Next experiment

Keep the revised prompt as the comparator. Test whether asking the coach to **compare before explaining** changes its choice of lesson: is there a clearly stronger, understandable alternative to the draft, and what can the child actually notice? For the engine arm, offer the verified consequence in board terms (the knight would attack both queen and rook), not just scores and a sample continuation. Do not enforce “always mention a better move”: keep the fork-absent and quiet controls, and accept other sound winning plans.

The current system calls the engine an optional cross-check and discourages prescribing a replacement without a hint. That may help explain the omission; the experiment did not isolate the cause. Try the comparative instruction alone before adding a structured tactical fact, so their effects are distinguishable. Leave transfer games sealed until a candidate improves on the development cases.

## Audit and reproduction

Used the [frozen priority benchmark and qualified judge](2026-11-29-coaching-priority.md) at commit `d1cc32debc8037ae85eb96bcf372aa1152dc04f5`, from a clean checkout. Seven boards × three repetitions per arm, one fresh call per answer, no rerolls, no holdout submissions, no new judge qualification. All returned the `gpt-6-astra` alias with low reasoning. The arm IDs are `astra-visual-v5-low`, `astra-judgment-v1-low`, and `astra-judgment-engine-v1-low`. For all 21 matched cells, the two revised arms had identical app request and system prompt hashes and identical user text before the engine supplement. The private judge brief was not added to candidate prompts.

126 calls (63 candidates + 63 absolute grades), **$3.079417 conservative estimated total** against a new $5 cap, no outstanding reservations or report integrity warnings. This excludes the earlier $2.35 judge qualification/sensitivity experiment. Repetitions measure variation, not 21 independent positions. No broader or held-out effectiveness, deployment speed, or player preference is established here.

Local raw evidence: `.coaching-eval/priority/20261129-comparison/`. Each arm has `candidates/transcripts/` (rendered prompts and responses), `grades/absolute-grades.jsonl` (individual grades and reasons), and `evaluation.json` (metrics and bindings). The shared `budget.jsonl` retains calls and reservations. Frozen engine artifact SHA-256: `92b2b0fd159a6df44defac7c187e337e1d406b63e18c92fda346159f55d15a94`. See the [priority run instructions](2026-11-29-coaching-priority.md#reproduce) and [engine evidence instructions](../../Tools/CoachingEval/README.md#experimental-stockfish-arm). No app, server, prompt, or grader was modified by this run.
