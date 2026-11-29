# Unseen bishop decisions: current coach vs. grounded Stockfish coach

**Tie on the reserved positions.** Both coaches gave useful, factually correct advice on all six attempts (two distinct positions, three calls each). Both warned against a bishop move that allows a knight fork and approved a similar-looking move that prepares castling. The new coach gave a clearer invitation to act on the warning, but used more jargon. This is evidence that it transferred those distinctions, not that it beat the live coach or improved middlegame strategy.

| What we checked | Current visual coach | Compare-first + grounded Stockfish |
| --- | ---: | ---: |
| Notices the fork after the bishop develops | 3/3 | 3/3 |
| Accepts sound development; doesn't invent an emergency | 3/3 | 3/3 |
| Mentions preparing to castle on the quiet board | 2/3 | 3/3 |
| Useful / planned (judgment ≥4/5 and no severe error) | 6/6 | 6/6 |
| Chess correctness and coaching judgment | 5/5 on every reply | 5/5 on every reply |
| Candidate API latency, median / slowest | 3.33s / 3.88s | 2.80s / 3.17s |
| Candidate generation estimate (six replies) | $0.090 | $0.099 |

All 12 replies arrived on the first attempt and received independent absolute grades from the same qualified judge; no severe errors or mechanical failures. Latencies are small, sequential samples, **not** a speed win: live engine searches would also take time (0.79s and 1.39s in the frozen local measurements). The complete transfer check cost **$0.5619055** including grading; cumulative ledger **$3.7486395 of $5**, zero unresolved reservations.

## What the player would see

- **The fork (White's fifth move).** The current coach: “Your bishop is out, but this knight can still take your pawn with check, attacking your king and rook at the same time.” The grounded coach: “Your bishop comes out, but this knight can take your pawn with check, then take your rook. Can you change your draft to stop that fork?” Both drew the correct b4→c2 arrow every time. The first explains the two targets in ordinary language; the second asks the player to do something about it without giving away a defense. All three grounded warnings used “draft” and “fork”; the judge gave them 4/5 for child clarity. The first two grounded warnings were identical.
- **Quiet development (White's seventh move).** The grounded coach: “Your move brings your bishop into play and clears the way to castle. If Black takes your pawn, this bishop can take back.” Both coaches correctly treated the pawn attack as manageable, not a reason to abandon development. The grounded coach mentioned castling every time; the current coach did twice and correctly described development and the recapture the other time. Neither prescribed a replacement move or claimed an attack on the king.

**Independent board audit:** After the first draft, `Be2 Nxc2+` attacks the king on e1 and rook on a1. Both king moves allow `...Nxa1`; `Qxc2` allows `...Bxc2`. The grounded coach once invited a countercheck: `Bb5+` is the only legal check from the original position and a sound alternative. After the second draft, `Bd3` clears f1; after `...dxc4` the bishop really can recapture on c4. All linked pieces and arrows in the twelve replies matched the displayed board. Neither coach had to recommend a sacrifice or retreat on these boards.

## What to test next

Keep the candidate frozen. These are **two opening decisions**, not two full playthroughs. Neither tests the original complaint about backing away in the middlegame when there is a stronger active plan. Before deployment, compare the two on fresh middlegames that distinguish active defense from wishful counterplay. Include positions where retreat *is* best so the test doesn't simply reward aggression. Then run the existing broader regressions. Do not reuse these two games as unseen evidence.

## Audit trail

- Execution commit `cdc0b57`. Configurations `astra-visual-v5-low` and `astra-judgment-consequences-v2-low` matched the saved runs by hash; both use the same model, effort and response contract. No prompt, judge, server or client changes.
- Reused the [previous experiment's](2026-11-29-compare-first.md#reproduction-and-next-decision) exact corpus, engine artifact, pricing and budget journal. Revalidated judge-v5's unexpired qualification and all frozen sensitivity checks **before** generation; no new calibration calls. The board briefs were not in candidate requests.
- To avoid paying again for the seven development boards, validated the full corpus, then selected **all and only** its holdout IDs using the benchmark CLI's diagnostic case selector. For each frozen candidate, used `run_candidates` in regression mode with `include_holdout=True`, `diagnostic_subset=True`, and the shared `BudgetedClient`. Only the grounded candidate received the original full-corpus-bound `EngineContext`. Graded with `grade_run` against the full original corpus; `write_report` returned zero integrity issues. Both manifests label this a diagnostic subset, not promotion evidence. No development answers were pooled with these results.
- Raw audit: `.coaching-eval/priority/20261129-transfer/{current,grounded}/`. Each contains rendered prompts/replies in `candidates/transcripts/`, individual reasons in `grades/absolute-grades.jsonl` and a report. Candidate-record SHA-256s: current `0346542ebce723768738d34f95f99c0913068eed99d897c535b315b24a24f9d1`; grounded `16982603acc0aae2b1d959fa375a7f7debd9c855a94b4bc69e5ae3bfaf612ddd`.
