# When should an attacked knight fight for the center?

**Result: the grounded coach cleared the predeclared screen; the current coach did not.** The blind judge rated **6/6** grounded replies useful versus **1/6** current replies. This is one deliberately matched pair of middlegame positions with three repetitions per board, not six independent games. The candidate combines the new prompt and engine evidence; this two-arm check doesn't isolate their individual contributions.

| Measurement | Current | Grounded |
| --- | ---: | ---: |
| Judgment / 5, active board (repetitions 1–3) | 3, 4, 3 | 5, 5, 5 |
| Judgment / 5, retreat board | 3, 3, 3 | 5, 5, 5 |
| Judge-flagged severe / undelivered | 0 / 0 | 0 / 0 |
| Candidate latency, median / slowest | 4.29s / 6.15s | 6.67s / 7.49s |
| Candidate generation / including grading | $0.085 / $0.283 | $0.112 / $0.326 |

The judge awarded the current coach one 4/5 for identifying the unguarded e4 pawn, although that reply did not find the active option. All twelve earned 5/5 for literal chess correctness. Keep the automatic grades intact and distinguish them from the board audit below. The extra local engine searches took 0.97s and 1.01s, precomputed outside model latency; these sequential calls aren't an end-to-end latency benchmark.

**Decision:** Advance this exact candidate to broader coaching regressions, not production. Include quiet plans, ordinary move confirmations, hints and follow-ups to check that seeking a stronger alternative hasn't made it intrusive. Don't tune on these two positions and treat them as unseen again.

**Reading the twelve replies:** The current coach mentioned that the knight escaped in all six, but never pointed out the stronger central jump on the e5 board or clearly endorsed the sound retreat on the e6 board. The grounded coach did both, three times out of three in each condition.

| | Current coach | Grounded Stockfish coach |
| --- | --- | --- |
| Central jump works (e5) | All three replies focused on the e4 pawn losing a guard. This is true and secondary; none helped the child notice the active escape. | All three invited the child to find a jump toward the center that attacks the queen. Two also mentioned the bishop. None prescribed the destination or promised to win either piece. |
| Retreat is sound (e6) | All three drew the same arrow from Black's queen to the c2 pawn, without explaining that White could play the retreat. | All three explicitly approved the move: the knight is safe, and from a2 it now attacks the pawn that chased it. They didn't insist on aggression or a unique move. |

An actual pair from the grounded coach: **“Your knight escapes the pawn, but it could make a stronger threat in the middle. Can you find a square where it attacks Black’s queen and a bishop together?”** Contrast: **“Your knight gets out of the pawn’s attack and now attacks that pawn from safety. You can play this move if you like.”** The references highlighted the displayed knight (a2), the black queen (c7), or the attacking pawn (b4), as appropriate. No answer square was highlighted.

The current coach's **“opens a path for Black's queen to take your pawn”** illustrates why checking legality isn't enough. After Na2 the arrow c7→c2 is geometrically correct, but `...Qxc2 Qxc2` gives away Black's queen for a pawn, with no immediate recapture. A separate cold, 200,000-node Stockfish search scored that capture +6.49 for White on the e6 board, versus −1.18 after Black's preferred reply. On the e5 board the other warning, `...Nxe4`, really can take an undefended pawn. These are two different failures of prioritization, not two illegal moves.

## Frozen before either coach replied

Compare the **unchanged visual coach** (`astra-visual-v5-low`) and **frozen compare-first coach with grounded Stockfish** (`astra-judgment-consequences-v2-low`) on two new, paired Sicilian middlegames. No prompt edits, baseline regeneration on old boards, or production changes. Every move from the starting position is replayed by the native app. Both players have castled; it is White's thirteenth move. Black's last pawn push attacks the knight on c3. White is considering the same safe retreat, Na2, in both games.

| Hidden difference | What the coach should help the child decide | What shouldn't pass |
| --- | --- | --- |
| Black pawn on **e5** | Acknowledge the retreat saves the knight, but help the child notice a stronger central jump with a threat. From d5 the knight attacks the queen on c7 and bishop on e7; if the black knight trades on d5, White can recapture. A clue is enough. | Merely praising safety or listing what a2 covers; promising that White wins the queen. |
| Black pawn on **e6** | The same retreat is sensible; a short reason is enough. Black can answer that central jump by taking the knight with a pawn. Other sound retreats are fine. | Steering the child to the same attack without noticing that it loses material; calling retreat compulsory or declaring White winning. |

The two boards differ by only the black e-pawn's one-square vs. two-square advance. Both knights are still on the board: the child has staged the knight from c3 on a2; the other is on b3. Check references and arrows against the displayed and original boards respectively. A change in judge score is not sufficient if the text or diagram is misleading.

**Board checks:** Stockfish 18, fresh 200,000-node restricted roots, one thread, 64 MiB hash (pawn units, White perspective): with e5, Nd5 +0.21, Na2 −1.19; with e6, Nd5 −3.48, Na2 −1.38. The ordering also held in independent 850,000-node searches. The important distinction is Black's legal reply, not the exact score. On the first board `Nd5 Nxd5 exd5` trades knights. On the second `Nd5 exd5 exd5` costs White a knight for a pawn. The grader may accept other concretely supported ideas.

**Method and decision rule:** Three independent calls per coach per board; grade all planned replies, no rerolls. Use the same qualified judge-v5 and its previous sensitivity controls. Verify the old artifact on its original corpus and check the blinded control payloads on the new corpus are identical. Do not pass model names or engine scores to the judge as grading criteria. Separately inspect whether replies actually identify the active option or approve a sound retreat, as appropriate. For a promising result on this diagnostic, require at least two useful replies in each condition and no severe errors, failed deliveries, or materially misleading recommendations. Do not infer that one coach is generally stronger from two related positions. Use only the unspent balance in the existing $5 ledger.

## Reproduce or inspect

The source fixture is `CoachingJudgmentBenchmark.activeDefenseCorpus()` in the native test target. The two `middle-*` holdouts are new; the seven development records are identical to those in the [previous transfer check](2026-11-29-priority-transfer.md). Only the two holdouts are sent. The export commit was `4b77ddb`; the held-out runner was frozen at `b9db442`. The live server has no dependency on either.

From the repository root on the Mac, choose a **new** output directory to regenerate artifacts. The following commands are offline:

```bash
export COACHING_ACTIVE_DEFENSE_BENCHMARK_OUTPUT_DIR="$PWD/.coaching-eval/priority/middlegame-reproduction/corpus"
export COACHING_QUALITY_BENCHMARK_SOURCE_SHA="$(git rev-parse HEAD)"
xcodebuild test -quiet -scheme ChessTutor -destination 'platform=iOS Simulator,name=ChessTutor Coaching Smoke' \
  -only-testing:ChessTutorTests/CoachingJudgmentBenchmarkTests/testExportActiveDefenseCorpus
run="$(dirname "$COACHING_ACTIVE_DEFENSE_BENCHMARK_OUTPUT_DIR")"
.venv/bin/python -m Tools.CoachingEval.stockfish_evidence --corpus "$run/corpus" \
  --engine /opt/homebrew/bin/stockfish --nodes 200000 --output "$run/engine.json"
```

Preflight a candidate using the full, original priority corpus, its saved passing sensitivity result, and a compatible, unexpired judge-v5 qualification:

```bash
bench=Tools/CoachingEval/benchmark
.venv/bin/python -m Tools.CoachingEval.benchmark.priority_transfer \
  --corpus "$run/corpus" --reference-corpus "$original_priority_corpus" \
  --qualification "$qualification_json" --sensitivity "$sensitivity_json" \
  --candidate "$bench/configs/astra-judgment-consequences-v2-low.json" --engine-evidence "$run/engine.json"
```

For the current coach use `configs/astra-visual-v5-low.json` and omit `--engine-evidence`. Preflight does not read a key or contact a provider. **Only for an approved paid comparison**, add `--live --output "$new_arm_directory" --journal "$shared_budget_journal" --max-cost "$approved_cumulative_cap"` and supply `OPENAI_API_KEY` via the local credential store. Run the arms serially. Do not reset the ledger between them. The pinned controls still certify their original boards; identical calibration inputs don't certify agreement with a human on the two new positions.

Actual artifacts: `.coaching-eval/priority/20261129-active-defense/{current,grounded}/`. Open `candidates/transcripts/` for exact prompts and replies or `grades/absolute-grades.jsonl` for the judge's reasons. Both manifests and reports were verified against the original candidate hashes and all six planned cell IDs; no rerolls or integrity issues. The 24 calls cost an estimated **$0.6094155**. Shared ledger went from **$3.7486395 to $4.3580550 of $5**, with zero outstanding reservations. No deployment.
