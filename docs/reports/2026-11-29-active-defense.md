# When should an attacked knight fight for the center?

## Frozen before either coach replied

Compare the **unchanged visual coach** (`astra-visual-v5-low`) and **frozen compare-first coach with grounded Stockfish** (`astra-judgment-consequences-v2-low`) on two new, paired Sicilian middlegames. No prompt edits, baseline regeneration on old boards, or production changes. Every move from the starting position is replayed by the native app. Both players have castled; it is White's thirteenth move. Black's last pawn push attacks the knight on c3. White is considering the same safe retreat, Na2, in both games.

| Hidden difference | What the coach should help the child decide | What shouldn't pass |
| --- | --- | --- |
| Black pawn on **e5** | Acknowledge the retreat saves the knight, but help the child notice a stronger central jump with a threat. From d5 the knight attacks the queen on c7 and bishop on e7; if the black knight trades on d5, White can recapture. A clue is enough. | Merely praising safety or listing what a2 covers; promising that White wins the queen. |
| Black pawn on **e6** | The same retreat is sensible; a short reason is enough. Black can answer that central jump by taking the knight with a pawn. Other sound retreats are fine. | Steering the child to the same attack without noticing that it loses material; calling retreat compulsory or declaring White winning. |

The two boards differ by only the black e-pawn's one-square vs. two-square advance. Both knights are still on the board: the child has staged the knight from c3 on a2; the other is on b3. Check references and arrows against the displayed and original boards respectively. A change in judge score is not sufficient if the text or diagram is misleading.

**Board checks:** Stockfish 18, fresh 200,000-node restricted roots, one thread, 64 MiB hash (pawn units, White perspective): with e5, Nd5 +0.21, Na2 −1.19; with e6, Nd5 −3.48, Na2 −1.38. The ordering also held in independent 850,000-node searches. The important distinction is Black's legal reply, not the exact score. On the first board `Nd5 Nxd5 exd5` trades knights. On the second `Nd5 exd5 exd5` costs White a knight for a pawn. The grader may accept other concretely supported ideas.

**Method and decision rule:** Three independent calls per coach per board; grade all planned replies, no rerolls. Use the same qualified judge-v5 and its previous sensitivity controls. Verify the old artifact on its original corpus and check the blinded control payloads on the new corpus are identical. Do not pass model names or engine scores to the judge as grading criteria. Separately inspect whether replies actually identify the active option or approve a sound retreat, as appropriate. For a promising result on this diagnostic, require at least two useful replies in each condition and no severe errors, failed deliveries, or materially misleading recommendations. Do not infer that one coach is generally stronger from two related positions. Use only the unspent balance in the existing $5 ledger.
