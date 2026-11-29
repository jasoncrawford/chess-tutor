# Leave the destination for the child to find

**Result: the clue improved, but the candidate did not pass the delivery gate.** The revised coach gave a source-only first threat hint 3/3 times and drew all six requested opening/draft arrows. It never pointed to the black queen while asking for the bishop capture. One of the three bishop replies was rejected because it linked the *source* in a board-answer mode that requires plain text on ordinary Help. The 20 delivered replies were all graded useful; there were 21 planned. Neither endgame arm was started, and the live app was not changed.

| Same seven turns × 3 | Current coach (saved) | Grounded v2 (saved) | Grounded v3 |
| --- | ---: | ---: | ---: |
| Delivered / planned | 21/21 | 21/21 | 20/21 |
| Useful / planned | 21/21 | 20/21 | 20/21 |
| First threat hints that left the threatened piece to find | 3/3 | 0/3 | 3/3 |
| Judge discovery scores for those hints, out of 5 | 5, 5, 5 | 3, 2, 2 | 5, 5, 5 |
| Delivered bishop replies linking the capture target | 0/3 | 1/3 | 0/2 |
| Requested move or revision had its arrow | 6/6 | 6/6 | 6/6 |
| Draft revisions retained the existing keep/change mode | 3/3 | 3/3 | 0/3 |
| Median delivered API time, fresh / conversation follow-up (not including local engine search) | 2.67 / 2.64 s | 2.79 / 2.81 s | 2.64 / 2.69 s |
| Coach generation cost estimate, excluding judge | $0.305 | $0.372 | $0.443 |

[Read every revised reply, its links and arrows, and its grade.](2026-11-29-discovery-clues-replies.md)

**What the child would see:** “The black rook is looking straight down the board. Which of your pieces could it capture? Tap that piece.” Only the rook was linked. After the wrong knight was tapped, the coach explained why it was safe without marking the right one. After the correct tap it acknowledged the threat and invited a saving move, in all three conversations.

**What failed:** In the rejected bishop reply the coach correctly explained that the queen attacks the bishop but a pawn can recapture. It then chose `findSafeCapture` and asked the child to tap a valuable piece. Its only link was “your bishop” (c4), not the queen (e6); no arrow. Both the native app contract and its Python mirror prohibit *all* links in that mode unless the child has just requested Hint. An offline replay accepted the identical words and interaction with the source link converted to plain text. The original reply is still counted as undelivered, not repaired or regraded.

**Another UI regression the score missed:** All three staged-knight demonstrations had the correct arrow and invited direct revision, but returned `stageMove` instead of `chooseWhetherToPlay`. Consequently the board still accepts the revision, but the separate “Try another move” control disappears. With an alternative arrow the app intentionally hides “Play this move” in either case. The judge's useful rating does not imply equivalent controls. Added `visualMetrics.draftRevisionModeChangedCells` after the run so future reports surface this difference; it did not change any grades or the stopping decision.

**Recommendation:** Keep the source-first explanation. In the next candidate, choose the interaction from what the child is doing *before* formatting links or arrows: a no-Hint tap question uses plain words; a revision stays in the draft decision mode even when demonstrating an alternative. Verify both with the original failing replies before running endgames.

**Accounting:** 21 new coach calls, 20 paid grades, zero retries or outstanding reservations from this run. Estimated cost **$0.9861300**. Together with the previous run and its retained 429 reservations, **$6.2394275 of $10** is accounted for. No further API calls made. Both diagnostic reports have zero integrity warnings; this is a behavioral failure, not a billing failure.

## Decision rule fixed before generation

Test a prompt-only successor to grounded v2. Keep the model, reasoning effort, engine evidence, native requests, visual contract, judge, and production configuration unchanged. A target can serve two roles: explaining an attack and answering the child's next puzzle. In that case the coach can name it while explaining the attack, but should link where to start looking, not where to finish. A first threat clue should let the child find the piece. After the child has found it, acknowledge it. A requested move demonstration should still have an arrow.

Three samples each on seven existing turns: playthrough `p07-defended-piece-answer`; visual `v03-source-hint`, `v04-move-hint`, `v05-draft-revision`, and the complete three-step `v02-threat` conversation. Compare against the identical saved v2 and current-coach inputs, without buying the same replies twice. Keep all cells; do not substitute a retry. These are development checks, not seven unseen positions.

Candidate: [grounded v3 config](../../Tools/CoachingEval/benchmark/configs/astra-judgment-discovery-v3-low.json), [full system prompt](../../Tools/CoachingEval/prompts/tutor-v14-judgment-v3.md). The candidate hash starts `296ddccb`, the system prompt hash `e7fd17d2`. V2 and v3 had matching rendered user-prompt and evidence hashes on all 21 cells; current and v3 had matching request hashes. The judge, corpus, and prices are the same as the [preceding regression](2026-11-29-broader-regression.md). The experiment uses `run_candidates(mode="regression", diagnostic_subset=True)` with the native cases above, full-corpus engine evidence, and grade_run on the corresponding full corpus. Rendered prompts/replies and grades are under `.coaching-eval/priority/20261129-discovery/{visual,playthrough}/revised/`.

Require all 21 delivered and graded, at least two useful (judgment ≥4, non-severe) per case, no severe verdict supported by board/UI inspection, and no confirmed discovery spoiler. On these cases specifically: no target links or arrows while inviting the child to find the capture or endangered knight; a source/direction clue rather than a solved move on all three first threat hints; both requested demonstrations retain legal move arrows; wrong and right taps get appropriate, different acknowledgments. A reply that evades the lesson to pass a mechanical check does not pass. Use `visualMetrics.protectedTargetCueCells` and `skippedFirstClueCells` from the standard report for reproducible diagnostics; read the words too. Only if this screen passes, evaluate all eight endgames three times per coach, current vs. revised. Up to $4.74 total incremental reservations/usage, under the original $10 limit.
